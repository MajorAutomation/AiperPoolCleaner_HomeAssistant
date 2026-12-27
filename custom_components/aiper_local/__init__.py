"""Local, no-cloud control of an Aiper pool cleaner over its service port (22222).

Talks directly to the device over that port and sends the same `AT+...` commands
captured from its own app traffic. No BLE, no AWS IoT, no firmware changes.
"""
from __future__ import annotations

import logging
from datetime import timedelta

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator

from dataclasses import dataclass

from .protocol import AiperShell, AiperState, AiperRecord, AiperSchedule

_LOGGER = logging.getLogger(__name__)

DOMAIN = "aiper_local"
PLATFORMS = ["sensor", "switch", "binary_sensor", "time"]

# Defaults used only when nothing has been read from the device yet (e.g.
# right after setup, before the first poll lands). Matches the schedule
# actually captured from the app (slot 0, mode 3, every day, 9am-4pm).
_SCHEDULE_DEFAULTS = {"slot": 0, "mode": 3, "day_mask_hex": "7F", "start": "09:00:00", "end": "16:00:00"}


@dataclass
class AiperData:
    info: AiperState | None
    record: AiperRecord | None
    schedule: AiperSchedule | None

SERVICE_SET_SCHEDULE = "set_schedule"
SET_SCHEDULE_SCHEMA = vol.Schema({
    vol.Required("slot"): cv.positive_int,
    vol.Required("mode"): cv.positive_int,
    vol.Required("days"): vol.All(cv.ensure_list, [vol.In(
        ["mon", "tue", "wed", "thu", "fri", "sat", "sun"])]),
    vol.Required("start"): cv.string,  # "HH:MM:SS"
    vol.Required("end"): cv.string,
})


class AiperCoordinator(DataUpdateCoordinator[AiperData]):
    def __init__(self, hass: HomeAssistant, host: str) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=30))
        self.shell = AiperShell(host)
        self.host = host
        # Static identity captured from the device's own {"type":"DevInfo"} reply
        # (model/serial/mac don't change; no AT command exposes them to re-query).
        self.device_info = DeviceInfo(
            identifiers={(DOMAIN, host)},
            manufacturer="Aiper",
            model="Surfer_S2",
            name="Aiper Pool Cleaner",
            sw_version="V1.0.6.0",
        )

    async def _async_update_data(self) -> AiperData:
        # Each read can come back empty on a given poll (see doc); keep
        # whatever was last known for that piece rather than blanking it.
        prev = self.data
        info = await self.shell.get_info()
        record = await self.shell.get_record()
        schedule = await self.shell.get_schedule()
        return AiperData(
            info=info if info is not None else (prev.info if prev else None),
            record=record if record is not None else (prev.record if prev else None),
            schedule=schedule if schedule is not None else (prev.schedule if prev else None),
        )


class AiperEntity(CoordinatorEntity[AiperCoordinator]):
    """Base for all aiper_local entities: groups them under one device tile
    on the Integrations page instead of listing them loose."""

    def __init__(self, coordinator: AiperCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info


async def async_write_schedule(coordinator: AiperCoordinator, **overrides) -> None:
    """Merge overrides onto the last known schedule (or the defaults) and write
    the full AT+TIMING=M command -- the device has no partial-update form, so
    an edit to just one field (one day, one time) still has to resend all of
    them. Used by the schedule time/switch entities for one-field edits."""
    data = coordinator.data
    current = data.schedule if data and data.schedule else None
    fields = {**_SCHEDULE_DEFAULTS}
    if current:
        fields.update(slot=current.slot, mode=current.mode,
                       day_mask_hex=current.day_mask_hex, start=current.start, end=current.end)
    fields.update(overrides)
    await coordinator.shell.set_schedule(**fields)
    await coordinator.async_request_refresh()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = AiperCoordinator(hass, entry.data["host"])
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def handle_set_schedule(call: ServiceCall) -> None:
        mask_hex = AiperShell.days_to_mask_hex(set(call.data["days"]))
        await async_write_schedule(
            coordinator, slot=call.data["slot"], mode=call.data["mode"],
            day_mask_hex=mask_hex, start=call.data["start"], end=call.data["end"],
        )

    hass.services.async_register(
        DOMAIN, SERVICE_SET_SCHEDULE, handle_set_schedule, schema=SET_SCHEDULE_SCHEMA
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return ok
