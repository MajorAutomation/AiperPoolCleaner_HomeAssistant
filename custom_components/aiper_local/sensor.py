from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from . import DOMAIN, AiperCoordinator, AiperEntity

_DAY_ORDER = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def _days_from_mask_hex(mask_hex: str) -> list[str]:
    mask = int(mask_hex, 16)
    return [d for i, d in enumerate(_DAY_ORDER) if mask & (1 << i)]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities):
    coordinator: AiperCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        AiperBatterySensor(coordinator),
        AiperModeSensor(coordinator),
        AiperSessionSensor(coordinator),
        AiperScheduleSensor(coordinator),
        AiperUptimeSensor(coordinator),
    ])


class AiperBatterySensor(AiperEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = "%"
    _attr_name = "Aiper Battery"
    _attr_unique_id = "aiper_local_battery"

    @property
    def native_value(self):
        data = self.coordinator.data
        return data.info.battery_pct if data and data.info else None


class AiperModeSensor(AiperEntity, SensorEntity):
    _attr_name = "Aiper Status"
    _attr_unique_id = "aiper_local_mode"

    # Confirmed 2026-12-27: bit 7 (0x80) = charging/dock active, low bits = base
    # mode. base_mode itself is 0 = standby, 1 = auto/cleaning; "100" never
    # appears in +INFO -- it's only the command value that requests standby,
    # and the firmware logs the resulting state as "100(standy)" (a naming
    # quirk), not what +INFO reports back.
    _BASE_MODES = {0: "standby", 1: "auto"}

    @property
    def native_value(self):
        data = self.coordinator.data
        if not data or not data.info:
            return None
        state = data.info
        base = self._BASE_MODES.get(state.base_mode, f"mode_{state.base_mode}")
        return f"charging_{base}" if state.charging else base


class AiperUptimeSensor(AiperEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = "min"
    _attr_name = "Aiper Uptime"
    _attr_unique_id = "aiper_local_uptime"

    @property
    def native_value(self):
        data = self.coordinator.data
        return data.info.uptime_min if data and data.info else None


class AiperSessionSensor(AiperEntity, SensorEntity):
    """Current/most recent session record (+RECORD?): type, start, end, duration.
    flag_a/flag_b/flag_c meaning is not yet decoded (see reference doc)."""

    _attr_name = "Aiper Session"
    _attr_unique_id = "aiper_local_session"

    # Observed record types; only 1, 5, 8 seen so far.
    _TYPES = {1: "clean", 5: "charge", 8: "type_8"}

    @property
    def native_value(self):
        data = self.coordinator.data
        if not data or not data.record:
            return None
        return self._TYPES.get(data.record.type, f"type_{data.record.type}")

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        if not data or not data.record:
            return {}
        r = data.record
        return {
            "start": f"{r.start_date} {r.start_time}",
            "end": f"{r.end_date} {r.end_time}",
            "duration_s": r.duration_s,
            "flag_a": r.flag_a,
            "flag_b": r.flag_b,
            "flag_c": r.flag_c,
        }


class AiperScheduleSensor(AiperEntity, SensorEntity):
    """Current cleaning schedule (+TIMING=R,-1), read back from the device itself."""

    _attr_name = "Aiper Schedule"
    _attr_unique_id = "aiper_local_schedule"

    @property
    def native_value(self):
        data = self.coordinator.data
        if not data or not data.schedule:
            return None
        s = data.schedule
        days = _days_from_mask_hex(s.day_mask_hex)
        day_str = "every day" if len(days) == 7 else "/".join(days)
        return f"{s.start}-{s.end} {day_str}"

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        if not data or not data.schedule:
            return {}
        s = data.schedule
        return {
            "slot": s.slot,
            "mode": s.mode,
            "day_mask_hex": s.day_mask_hex,
            "days": _days_from_mask_hex(s.day_mask_hex),
            "start": s.start,
            "end": s.end,
        }
