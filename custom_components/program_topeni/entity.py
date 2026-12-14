"""Společný základ entit."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, NAME
from .controller import ProgramController


class ProgramEntity(Entity):
    _attr_has_entity_name = True
    _attr_name = None  # entita = hlavní funkce zařízení → switch.program_topeni, sensor.program_topeni
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, controller: ProgramController, platform: str) -> None:
        self.controller = controller
        self._attr_unique_id = f"{entry.entry_id}_{platform}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.controller.async_add_listener(self.async_write_ha_state))
