"""Senzor s teplotou aktuálního úseku programu."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ProgramConfigEntry
from .entity import ProgramEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ProgramConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([ProgramSensor(entry, entry.runtime_data, "sensor")])


class ProgramSensor(ProgramEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:thermostat-auto"
    # Celý program je velký a mění se zřídka – do historie ho neukládat.
    _unrecorded_attributes = frozenset({"schedule", "climate_entity"})

    @property
    def native_value(self) -> float:
        return self.controller.current_state().temperature

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        change = self.controller.next_change
        return {
            "next_change": change.when.isoformat() if change else None,
            "next_temperature": change.temperature if change else None,
            "day_type": self.controller.current_state().day_type,
            "climate_entity": self.controller.climate_entity,
            "schedule": self.controller.data,
        }
