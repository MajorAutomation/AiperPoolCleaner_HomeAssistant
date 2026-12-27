from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorDeviceClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from . import DOMAIN, AiperCoordinator, AiperEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities):
    coordinator: AiperCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([AiperChargingSensor(coordinator)])


class AiperChargingSensor(AiperEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING
    _attr_name = "Aiper Charging"
    _attr_unique_id = "aiper_local_charging"

    @property
    def is_on(self):
        data = self.coordinator.data
        return data.info.charging if data and data.info else None
