"""Shared freshness and device metadata for read-only entities."""
from homeassistant.helpers.entity import DeviceInfo, Entity

from .const import DOMAIN


class SkjEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, coordinator, key: str, name: str) -> None:
        self.coordinator = coordinator
        self.key = key
        self._attr_name = name
        self._attr_unique_id = f"{coordinator.address}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.address)},
            name="SKJ 智能马桶",
            manufacturer="SKJ",
            model="VCX-Knob protocol",
        )

    @property
    def available(self) -> bool:
        return self.coordinator.value(self.key) is not None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.add_listener(self.async_write_ha_state))
