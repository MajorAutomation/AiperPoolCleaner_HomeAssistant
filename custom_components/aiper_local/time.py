from __future__ import annotations

import datetime as dt

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from . import DOMAIN, AiperCoordinator, AiperEntity, async_write_schedule


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities):
    coordinator: AiperCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        AiperScheduleTime(coordinator, "start", "Aiper Schedule Start"),
        AiperScheduleTime(coordinator, "end", "Aiper Schedule End"),
    ])


class AiperScheduleTime(AiperEntity, TimeEntity):
    """Editable start/end time for the cleaning schedule. Writing either one
    reads the last-known schedule back from the coordinator and resends it
    with just this field changed (AT+TIMING=M has no partial-update form)."""

    def __init__(self, coordinator: AiperCoordinator, field: str, name: str) -> None:
        super().__init__(coordinator)
        self._field = field
        self._attr_name = name
        self._attr_unique_id = f"aiper_local_schedule_{field}"

    @property
    def native_value(self) -> dt.time | None:
        data = self.coordinator.data
        if not data or not data.schedule:
            return None
        h, m, s = (int(x) for x in getattr(data.schedule, self._field).split(":"))
        return dt.time(h, m, s)

    async def async_set_value(self, value: dt.time) -> None:
        await async_write_schedule(self.coordinator, **{self._field: value.strftime("%H:%M:%S")})
