"""Require explicit user selection of a matching, connectable BLE device."""
from __future__ import annotations

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.components import bluetooth
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback

from .const import CONF_ENABLE_CONTROLS, DOMAIN
from .discovery import compatible, valid_address


class SkjConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """No auto-connect before config; user chooses one currently advertised device."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        candidates = {}
        for info in bluetooth.async_discovered_service_info(self.hass, connectable=True):
            address = info.address.upper()
            if valid_address(address) and compatible(info.name or "", info.service_uuids):
                candidates[address] = f"SKJ / {info.name or 'VCX-Knob'} ({address})"

        errors = {}
        if user_input is not None:
            address = str(user_input.get(CONF_ADDRESS, "")).upper()
            if address not in candidates:
                errors["base"] = "device_not_found"
            else:
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="SKJ 智能马桶", data={CONF_ADDRESS: address})

        if not candidates:
            return self.async_abort(reason="no_devices_found")
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_ADDRESS): vol.In(candidates)}),
            errors=errors,
        )


    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return SkjOptionsFlow()


class SkjOptionsFlow(config_entries.OptionsFlow):
    """Control is opt-in; reload disarms and clears pending state."""

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Required(CONF_ENABLE_CONTROLS,
                    default=self.config_entry.options.get(CONF_ENABLE_CONTROLS, False)): bool,
            }),
        )
