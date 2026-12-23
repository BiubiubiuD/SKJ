"""Night-light switch; only valid notifications change its state."""
from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError

from .commands import CommandRejected
from .entity import SkjEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([SkjNightLight(entry.runtime_data, "night_light_control", "夜灯控制")])


class SkjNightLight(SkjEntity, SwitchEntity):
    @property
    def available(self):
        return self.coordinator.can_control and self.is_on is not None

    @property
    def is_on(self):
        return self.coordinator.value("night_light")

    async def _set(self, value):
        try:
            await self.coordinator.command("night_light", value)
        except CommandRejected as err:
            raise HomeAssistantError(str(err)) from err

    async def async_turn_on(self, **kwargs):
        await self._set(True)

    async def async_turn_off(self, **kwargs):
        await self._set(False)
