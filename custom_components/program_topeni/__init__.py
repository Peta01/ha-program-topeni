"""Program topení: podle týdenního programu posílá termostatu požadovanou teplotu."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from . import scheduler
from .const import (
    CONF_CLIMATE,
    DOMAIN,
    FRONTEND_URL,
    SERVICE_APPLY_NOW,
    SERVICE_CANCEL_VACATION,
    SERVICE_SET_SCHEDULE,
    SERVICE_SET_VACATION,
)
from .controller import ProgramController

PLATFORMS = [Platform.SENSOR, Platform.SWITCH]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type ProgramConfigEntry = ConfigEntry[ProgramController]

# Detailní validace programu je v scheduler.validate_programs (potřebuje rozsah termostatu).
SET_SCHEDULE_SCHEMA = vol.Schema(
    {
        vol.Optional("mode"): vol.In(scheduler.MODES),
        vol.Optional("week"): dict,
        vol.Optional("templates"): dict,
    }
)

SET_VACATION_SCHEMA = vol.Schema(
    {
        vol.Required("type"): vol.In(scheduler.VACATION_TYPES),
        vol.Optional("start"): cv.datetime,
        vol.Optional("end"): cv.datetime,
        vol.Optional("away_temp"): vol.Coerce(float),
    }
)


def _local(value: datetime | None) -> datetime | None:
    """Čas bez zóny ze služby bereme jako místní čas."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=dt_util.get_default_time_zone())
    return dt_util.as_local(value)


def _controller(hass: HomeAssistant) -> ProgramController:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    raise ServiceValidationError("Integrace Program topení není načtená")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async def set_schedule(call: ServiceCall) -> None:
        await _controller(hass).async_set_schedule(dict(call.data))

    async def set_vacation(call: ServiceCall) -> None:
        await _controller(hass).async_set_vacation(
            call.data["type"],
            _local(call.data.get("start")),
            _local(call.data.get("end")),
            call.data.get("away_temp"),
        )

    async def cancel_vacation(call: ServiceCall) -> None:
        await _controller(hass).async_cancel_vacation()

    async def apply_now(call: ServiceCall) -> None:
        await _controller(hass).async_apply_now()

    hass.services.async_register(DOMAIN, SERVICE_SET_SCHEDULE, set_schedule, SET_SCHEDULE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_SET_VACATION, set_vacation, SET_VACATION_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_CANCEL_VACATION, cancel_vacation)
    hass.services.async_register(DOMAIN, SERVICE_APPLY_NOW, apply_now)

    card = Path(__file__).parent / "frontend" / "program-topeni-card.js"
    if card.is_file():
        await hass.http.async_register_static_paths([StaticPathConfig(FRONTEND_URL, str(card), True)])
        version = (await hass.async_add_executor_job(card.stat)).st_mtime_ns
        add_extra_js_url(hass, f"{FRONTEND_URL}?v={version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ProgramConfigEntry) -> bool:
    climate_entity = entry.options.get(CONF_CLIMATE, entry.data[CONF_CLIMATE])
    controller = ProgramController(hass, climate_entity)
    entry.runtime_data = controller
    await controller.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ProgramConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        entry.runtime_data.async_stop()
    return unloaded


async def _async_update_listener(hass: HomeAssistant, entry: ProgramConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
