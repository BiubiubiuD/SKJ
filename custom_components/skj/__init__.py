"""SKJ local read-only Home Assistant integration."""
from homeassistant.const import CONF_ADDRESS, Platform

from .coordinator import SkjCoordinator

PLATFORMS = (Platform.BINARY_SENSOR, Platform.SENSOR)


async def async_setup_entry(hass, entry):
    """Create the session only after HA has accepted the selected config entry."""
    coordinator = SkjCoordinator(hass, entry.data[CONF_ADDRESS])
    entry.runtime_data = coordinator
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        coordinator.start()
    except BaseException:
        await coordinator.stop()
        raise
    return True


async def async_unload_entry(hass, entry):
    """Stop sessions on successful unload."""
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.stop()
        return True
    return False
