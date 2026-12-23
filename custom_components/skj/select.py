"""Bounded heat settings; not actual measured temperatures."""
from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError

from .commands import CommandRejected
from .entity import SkjEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        SkjHeatSelect(entry.runtime_data, "water_level", "设定水温档位"),
        SkjHeatSelect(entry.runtime_data, "seat_level", "设定座温档位"),
        SkjHeatSelect(entry.runtime_data, "air_level", "设定风温档位"),
    ])


class SkjHeatSelect(SkjEntity, SelectEntity):
    _attr_options = ["off", "low", "medium", "high"]
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator, field, name):
        super().__init__(coordinator, field + "_control", name)
        self.field = field

    @property
    def available(self):
        return self.coordinator.can_control and self.current_option is not None

    @property
    def current_option(self):
        return self.coordinator.value(self.field)

    async def async_select_option(self, option):
        try:
            await self.coordinator.command(self.field, option)
        except CommandRejected as err:
            raise HomeAssistantError(str(err)) from err
