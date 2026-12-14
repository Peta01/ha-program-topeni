"""Config flow: výběr termostatu (climate entity)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

from .const import CONF_CLIMATE, DOMAIN, NAME


def _schema(default: str | None = None) -> vol.Schema:
    key = vol.Required(CONF_CLIMATE, default=default) if default else vol.Required(CONF_CLIMATE)
    return vol.Schema({key: EntitySelector(EntitySelectorConfig(domain="climate"))})


class ProgramTopeniConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=NAME, data=user_input)
        return self.async_show_form(step_id="user", data_schema=_schema())

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return ProgramTopeniOptionsFlow()


class ProgramTopeniOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_CLIMATE, self.config_entry.data[CONF_CLIMATE])
        return self.async_show_form(step_id="init", data_schema=_schema(current))
