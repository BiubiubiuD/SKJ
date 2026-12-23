"""Read-only switch-like state, no physical control."""
from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

from .entity import SkjEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        SkjBinarySensor(entry.runtime_data, "occupied", "入座", BinarySensorDeviceClass.OCCUPANCY),
        SkjBinarySensor(entry.runtime_data, "night_light", "夜灯", None),
    ])


class SkjBinarySensor(SkjEntity, BinarySensorEntity):
    def __init__(self, coordinator, key, name, device_class):
        super().__init__(coordinator, key, name)
        self._attr_device_class = device_class
        # Occupancy is household-sensitive; enable explicitly if needed.
        if key == "occupied":
            self._attr_entity_registry_enabled_default = False

    @property
    def is_on(self):
        return self.coordinator.value(self.key)
