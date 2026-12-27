"""Framework-independent protocol client for the Aiper's service port (22222).

No homeassistant imports here on purpose, so this module can be exercised directly
against the real device for testing, outside of a running HA instance.
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass

SHELL_PORT = 22222
INFO_RE = re.compile(r"\+INFO:(\d+),(\d+),(\d+),(\d+),(\d+)")
RECORD_RE = re.compile(
    r"\+RECORD:(\d+),(\d{4}-\d{2}-\d{2}),(\d{2}:\d{2}:\d{2}),(\d+),"
    r"(\d{4}-\d{2}-\d{2}),(\d{2}:\d{2}:\d{2}),(\d+),(\d+),(\d+)"
)
TIMING_RE = re.compile(
    r"\+TIMING:(\d+),\[(\d+),(\d+),([0-9A-Fa-f]{2}),(\d{2}:\d{2}:\d{2})-(\d{2}:\d{2}:\d{2})\]"
)


@dataclass
class AiperState:
    mode_raw: int
    substate: int
    battery_pct: int
    flag: int
    uptime_min: int

    @property
    def charging(self) -> bool:
        return bool(self.mode_raw & 0x80)

    @property
    def base_mode(self) -> int:
        return self.mode_raw & 0x7F


@dataclass
class AiperRecord:
    """A cleaning/charging session record, including the currently in-progress one.
    flag_a/flag_b/flag_c: meaning not yet decoded (three single-digit fields
    interleaved with the date/time/duration fields in every capture so far)."""
    type: int
    start_date: str
    start_time: str
    flag_a: int
    end_date: str
    end_time: str
    flag_b: int
    duration_s: int
    flag_c: int


@dataclass
class AiperSchedule:
    slot: int
    mode: int
    day_mask_hex: str
    start: str
    end: str


class AiperShell:
    """One-shot TCP connection to the device's service port for a single command."""

    def __init__(self, host: str) -> None:
        self.host = host

    async def _send(self, cmd: str, window: float = 2.5) -> bytes:
        reader, writer = await asyncio.open_connection(self.host, SHELL_PORT)
        try:
            writer.write((cmd + "\r\n").encode())
            await writer.drain()
            out = b""
            loop = asyncio.get_event_loop()
            end = loop.time() + window
            while loop.time() < end:
                try:
                    chunk = await asyncio.wait_for(reader.read(4096), timeout=0.3)
                    if chunk:
                        out += chunk
                except asyncio.TimeoutError:
                    continue
            return out
        finally:
            writer.close()
            await writer.wait_closed()

    # A read query (AT+INFO?, AT+RECORD?, ...) sent bare over the shell's `at`
    # passthrough never gets a visible reply: the ESP32 only prints/dispatches
    # a reply for a request it registered a callback for, which only happens
    # for requests that arrive via BLE carrying their own small integer "@id"
    # (e.g. "AT+INFO?@6"). Appending our own "@<id>" makes the MCU reply and
    # the content prints via at_cmd_process regardless of whether the ESP32
    # has a real channel registered for that id (an "unhandler channel N"
    # error is harmless and expected; the reply text still prints before it).
    # Picked high enough to avoid colliding with the app's own low channel
    # numbers (@1 was seen to hit a real registered channel and trigger an
    # actual AWS cloud publish -- exactly what this integration avoids).
    _QUERY_CHANNEL = 200

    async def get_info(self) -> AiperState | None:
        raw = await self._send(f"at AT+INFO?@{self._QUERY_CHANNEL}")
        m = INFO_RE.search(raw.decode(errors="replace"))
        if not m:
            return None
        mode_raw, substate, battery, flag, uptime = (int(x) for x in m.groups())
        return AiperState(mode_raw, substate, battery, flag, uptime)

    async def get_record(self) -> AiperRecord | None:
        """Current/most recent session record (confirmed to reflect an
        in-progress session when queried mid-clean or mid-charge)."""
        raw = await self._send(f"at AT+RECORD?@{self._QUERY_CHANNEL}")
        m = RECORD_RE.search(raw.decode(errors="replace"))
        if not m:
            return None
        g = m.groups()
        return AiperRecord(
            type=int(g[0]), start_date=g[1], start_time=g[2], flag_a=int(g[3]),
            end_date=g[4], end_time=g[5], flag_b=int(g[6]),
            duration_s=int(g[7]), flag_c=int(g[8]),
        )

    async def get_schedule(self) -> AiperSchedule | None:
        """Confirmed 2026-12-27: AT+TIMING=R,-1 reliably reads back the
        schedule set via AT+TIMING=M,... (same @id trick as get_info)."""
        raw = await self._send(f"at AT+TIMING=R,-1@{self._QUERY_CHANNEL}")
        m = TIMING_RE.search(raw.decode(errors="replace"))
        if not m:
            return None
        count, slot, mode, mask_hex, start, end = m.groups()
        return AiperSchedule(slot=int(slot), mode=int(mode), day_mask_hex=mask_hex, start=start, end=end)

    async def set_mode(self, mode: int) -> None:
        """mode: 1 = auto/clean, 0 = stop/standby (the firmware logs the resulting
        state as "100(standy)" but the wire command value to request it is 0, not
        100 -- confirmed 2026-12-27 by a real app-triggered AT+MODE=1 capture
        followed by a live AT+MODE=0 test: "+OK", "work mode 1(auto) -> 100(standy)",
        and a real clean record saved). Like every AT+ command, this needs its own
        "@<id>" suffix or the MCU silently ignores it -- same fix as get_info()."""
        await self._send(f"at AT+MODE={mode}@{self._QUERY_CHANNEL}")

    @staticmethod
    def format_schedule_cmd(slot: int, mode: int, day_mask_hex: str, start: str, end: str) -> str:
        """day_mask_hex: 2-char hex bitmask, e.g. '7F' = every day. start/end: HH:MM:SS.
        Pulled out as a pure function so the exact wire format can be unit-tested
        without touching the real device's live schedule."""
        return f"at AT+TIMING=M,{slot},{mode},{day_mask_hex},{start}-{end}"

    async def set_schedule(self, slot: int, mode: int, day_mask_hex: str, start: str, end: str) -> None:
        await self._send(self.format_schedule_cmd(slot, mode, day_mask_hex, start, end))

    DAY_ORDER = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

    @staticmethod
    def days_to_mask_hex(days: set[str]) -> str:
        """days: subset of {'mon','tue','wed','thu','fri','sat','sun'}.
        Bit order unconfirmed beyond 0x7F = every day; assumed mon=bit0..sun=bit6
        pending a single-day capture to verify. Flag this if a single-day test
        doesn't match the expected bit."""
        mask = 0
        for i, d in enumerate(AiperShell.DAY_ORDER):
            if d in days:
                mask |= 1 << i
        return f"{mask:02X}"

    @staticmethod
    def mask_hex_to_days(mask_hex: str) -> set[str]:
        mask = int(mask_hex, 16)
        return {d for i, d in enumerate(AiperShell.DAY_ORDER) if mask & (1 << i)}
