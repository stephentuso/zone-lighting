"""Config flow for Adaptive Lighting integration."""

from __future__ import annotations

import logging

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import (
    CONF_NAME,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import ObjectSelector

from .const import (  # pylint: disable=unused-import
    DOMAIN,
    OPTIONS_LIST,
)

_LOGGER = logging.getLogger(__name__)

# Hassfest doesn't allow URLs in translations
OPTIONS_PLACEHOLDERS = {
    "docs_url": "https://github.com/stephentuso/zone-lighting#readme"
}

# Options that are stored as a list of names, but edited as a list of objects
NAME_LIST_OPTIONS = {
    params["name"]
    for params in OPTIONS_LIST
    if isinstance(params["ui"], ObjectSelector)
}


def _names_to_items(names: list[str]) -> list[dict[str, str]]:
    """Convert stored names to the value of a name list selector."""
    return [{CONF_NAME: name} for name in names if name]


def _items_to_names(items: list[dict[str, str]]) -> list[str]:
    """Convert the value of a name list selector to the names to store."""
    return [item[CONF_NAME] for item in items if item[CONF_NAME]]


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Zone Lighting."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Handle the initial step."""
        errors = {}

        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_NAME])
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_NAME): str}),
            errors=errors,
        )

    async def async_step_import(self, user_input=None):
        """Handle configuration by YAML file."""
        await self.async_set_unique_id(user_input[CONF_NAME])
        # Keep a list of switches that are configured via YAML
        data = self.hass.data.setdefault(DOMAIN, {})
        data.setdefault("__yaml__", set()).add(self.unique_id)

        for entry in self._async_current_entries():
            if entry.unique_id == self.unique_id:
                self.hass.config_entries.async_update_entry(entry, data=user_input)
                self._abort_if_unique_id_configured()

        return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):  # noqa: ARG004
        """Get the options flow for this handler."""
        return OptionsFlowHandler()


class OptionsFlowHandler(config_entries.OptionsFlow):
    """Options flow for Zone Lighting."""

    async def async_step_init(self, user_input=None):
        """Handle options flow."""
        conf = self.config_entry
        if conf.source == config_entries.SOURCE_IMPORT:
            return self.async_show_form(
                step_id="init",
                data_schema=None,
                description_placeholders=OPTIONS_PLACEHOLDERS,
            )
        errors = {}
        if user_input is not None:
            options = {
                name: _items_to_names(value) if name in NAME_LIST_OPTIONS else value
                for name, value in user_input.items()
            }
            return self.async_create_entry(title="", data=options)

        options_schema = {}
        for params in OPTIONS_LIST:
            name = params["name"]
            current_value = conf.options.get(name, params["default"])
            if name in NAME_LIST_OPTIONS:
                current_value = _names_to_items(current_value)
            key = (
                vol.Required(name, default=current_value)
                if params["required"]
                else vol.Optional(name, default=current_value)
            )
            options_schema[key] = params["ui"]

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(options_schema),
            errors=errors,
            description_placeholders=OPTIONS_PLACEHOLDERS,
        )
