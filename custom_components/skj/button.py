"""Opt-in one-shot SKJ actions, separate from observed sensor state."""
from homeassistant.components.button import ButtonEntity
from homeassistant.exceptions import HomeAssistantError

from .commands import ACTIONS, CommandRejected
from .entity import SkjEntity


NAMES = {
    "small_flush": "小冲（现场）", "large_flush": "大冲（现场）",
    "rear_wash": "臀洗（现场）", "front_wash": "妇洗（现场）",
    "dry": "烘干（现场）", "lid_toggle": "翻盖（现场）",
    "bubble": "气泡（现场）", "bowl_prewet": "润壁（现场）",
    "nozzle_self_clean": "喷杆自洁（现场）", "stop": "停止清洗",
    "status_query": "刷新状态（已知查询）",
    "commission": "开启现场调试（120秒）", "disarm": "结束现场调试",
}


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        SkjButton(entry.runtime_data, key, name)
        for key, name in NAMES.items()
    ])


class SkjButton(SkjEntity, ButtonEntity):
    def __init__(self, coordinator, key, name):
        super().__init__(coordinator, key, name)
        # All physical actions except stop disabled by default in registry.
        self._attr_entity_registry_enabled_default = key in {"commission", "disarm", "stop", "status_query"}

    @property
    def available(self):
        if not self.coordinator.can_control:
            return False
        return (self.key in {"commission", "disarm", "stop", "status_query"}
                or self.coordinator.commissioned)

    async def async_press(self):
        try:
            if self.key == "commission":
                self.coordinator.commission()
            elif self.key == "disarm":
                self.coordinator.disarm()
            elif self.key in ACTIONS:
                await self.coordinator.command(self.key)
        except CommandRejected as err:
            raise HomeAssistantError(str(err)) from err
