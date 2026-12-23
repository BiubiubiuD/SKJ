"""Observed temperature settings, not actual measured temperatures."""
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity

from .entity import SkjEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        SkjSettingSensor(entry.runtime_data, "water_level", "水温档位"),
        SkjSettingSensor(entry.runtime_data, "seat_level", "座温档位"),
        SkjSettingSensor(entry.runtime_data, "air_level", "风温档位"),
    ])


class SkjSettingSensor(SkjEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["off", "low", "medium", "high"]

    @property
    def native_value(self):
        return self.coordinator.value(self.key)
