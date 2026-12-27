from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from . import DOMAIN, AiperCoordinator, AiperEntity, async_write_schedule
from .protocol import AiperShell

_DAY_LABELS = {
    "mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday",
    "fri": "Friday", "sat": "Saturday", "sun": "Sunday",
}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities):
    coordinator: AiperCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        AiperCleaningSwitch(coordinator),
        *[AiperScheduleDaySwitch(coordinator, day) for day in AiperShell.DAY_ORDER],
    ])


class AiperCleaningSwitch(AiperEntity, SwitchEntity):
    """Start/stop autonomous cleaning. Reflects the device's own reported mode
    (base_mode 1 = auto/cleaning) -- reliable now that AT+INFO?@<id> reads work
    (confirmed 2026-12-27). Falls back to an optimistic guess only until the
    next poll lands, so the UI doesn't sit stale while a command is in flight."""

    _attr_name = "Aiper Cleaning"
    _attr_unique_id = "aiper_local_cleaning"

    def __init__(self, coordinator: AiperCoordinator) -> None:
        super().__init__(coordinator)
        self._optimistic: bool | None = None

    @property
    def is_on(self) -> bool:
        data = self.coordinator.data
        if data and data.info:
            self._optimistic = None
            return data.info.base_mode == 1
        return bool(self._optimistic)

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.shell.set_mode(1)  # auto/clean
        self._optimistic = True
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.shell.set_mode(0)  # stop/standby
        self._optimistic = False
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()


class AiperScheduleDaySwitch(AiperEntity, SwitchEntity):
    """One toggle per weekday for the cleaning schedule's day mask. Reads
    whether its bit is set in the last-known day_mask_hex; writing it merges
    onto the current mask and resends the full schedule."""

    def __init__(self, coordinator: AiperCoordinator, day: str) -> None:
        super().__init__(coordinator)
        self._day = day
        self._attr_name = f"Aiper Schedule {_DAY_LABELS[day]}"
        self._attr_unique_id = f"aiper_local_schedule_{day}"

    @property
    def is_on(self) -> bool:
        data = self.coordinator.data
        if not data or not data.schedule:
            return False
        return self._day in AiperShell.mask_hex_to_days(data.schedule.day_mask_hex)

    async def async_turn_on(self, **kwargs) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set(False)

    async def _set(self, on: bool) -> None:
        data = self.coordinator.data
        days = AiperShell.mask_hex_to_days(data.schedule.day_mask_hex) if data and data.schedule else set()
        if on:
            days.add(self._day)
        else:
            days.discard(self._day)
        await async_write_schedule(self.coordinator, day_mask_hex=AiperShell.days_to_mask_hex(days))
