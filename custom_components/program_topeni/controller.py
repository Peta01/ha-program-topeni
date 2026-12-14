"""Řízení programu: uložená data, plánování přechodů a posílání teploty termostatu."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
import logging
from typing import Any

from homeassistant.components.climate import ATTR_MAX_TEMP, ATTR_MIN_TEMP
from homeassistant.const import ATTR_ENTITY_ID, ATTR_TEMPERATURE, EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import scheduler
from .const import DOMAIN, FALLBACK_MAX_TEMP, FALLBACK_MIN_TEMP, STORAGE_KEY, STORAGE_VERSION

_LOGGER = logging.getLogger(__name__)


class ProgramController:
    """Jedna instance na config entry (integrace má jen jednu)."""

    def __init__(self, hass: HomeAssistant, climate_entity: str) -> None:
        self.hass = hass
        self.climate_entity = climate_entity
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self.data: dict[str, Any] = scheduler.default_data()
        self.next_change: scheduler.Change | None = None
        self._unsub_timer: CALLBACK_TYPE | None = None
        self._unsub_started: CALLBACK_TYPE | None = None
        self._listeners: list[Callable[[], None]] = []

    # ------------------------------------------------------------------ životní cyklus

    async def async_start(self) -> None:
        self.data = scheduler.merge_defaults(await self._store.async_load())
        if self.hass.is_running:
            await self._async_refresh(apply=True)
        else:
            # Při startu HA počkat, až bude termostat k dispozici.
            self._schedule_next()

            async def _started(_event: Event) -> None:
                self._unsub_started = None
                await self._async_refresh(apply=True)

            self._unsub_started = self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _started)

    @callback
    def async_stop(self) -> None:
        if self._unsub_timer:
            self._unsub_timer()
            self._unsub_timer = None
        if self._unsub_started:
            self._unsub_started()
            self._unsub_started = None

    # ------------------------------------------------------------------ posluchači (entity)

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    # ------------------------------------------------------------------ stav

    @property
    def enabled(self) -> bool:
        return bool(self.data["enabled"])

    def current_state(self) -> scheduler.State:
        return scheduler.state_at(self.data, dt_util.now(), dt_util.get_default_time_zone())

    def temp_range(self) -> tuple[float, float]:
        state = self.hass.states.get(self.climate_entity)
        if state is None:
            return FALLBACK_MIN_TEMP, FALLBACK_MAX_TEMP
        try:
            return (
                float(state.attributes.get(ATTR_MIN_TEMP, FALLBACK_MIN_TEMP)),
                float(state.attributes.get(ATTR_MAX_TEMP, FALLBACK_MAX_TEMP)),
            )
        except (TypeError, ValueError):
            return FALLBACK_MIN_TEMP, FALLBACK_MAX_TEMP

    # ------------------------------------------------------------------ změny (služby, vypínač)

    async def async_set_enabled(self, enabled: bool) -> None:
        self.data["enabled"] = enabled
        await self._async_save()
        await self._async_refresh(apply=enabled)

    async def async_set_schedule(self, payload: dict[str, Any]) -> None:
        merged = {key: payload.get(key, self.data[key]) for key in ("mode", "week", "templates")}
        try:
            programs = scheduler.validate_programs(merged, *self.temp_range())
        except scheduler.ScheduleError as err:
            raise ServiceValidationError(f"Neplatný program: {err}") from err
        self.data.update(programs)
        await self._async_save()
        await self._async_refresh(apply=True)

    async def async_set_vacation(
        self, kind: str, start: datetime | None, end: datetime | None, away_temp: float | None
    ) -> None:
        try:
            if away_temp is not None:
                away_temp = scheduler.validate_away_temp(away_temp, *self.temp_range())
            vacation = scheduler.validate_vacation(kind, start or dt_util.now(), end)
        except scheduler.ScheduleError as err:
            raise ServiceValidationError(f"Neplatná dovolená: {err}") from err
        if end is not None and end <= dt_util.now():
            raise ServiceValidationError("Konec dovolené je v minulosti")
        if away_temp is not None:
            self.data["away_temp"] = away_temp
        self.data["vacation"] = vacation
        await self._async_save()
        await self._async_refresh(apply=True)

    async def async_cancel_vacation(self) -> None:
        self.data["vacation"] = None
        await self._async_save()
        await self._async_refresh(apply=True)

    async def async_apply_now(self) -> None:
        if not self.enabled:
            raise ServiceValidationError("Program topení je vypnutý")
        await self._async_send(self.current_state().temperature)

    # ------------------------------------------------------------------ vnitřní

    async def _async_save(self) -> None:
        await self._store.async_save(self.data)

    async def _async_refresh(self, apply: bool) -> None:
        """Uklidí skončenou dovolenou, případně pošle teplotu a naplánuje příští přechod."""
        if scheduler.vacation_finished(self.data, dt_util.now()):
            _LOGGER.info("Dovolená skončila, program se vrací k normálu")
            self.data["vacation"] = None
            await self._async_save()
        if apply and self.enabled:
            await self._async_send(self.current_state().temperature)
        self._schedule_next()

    @callback
    def _schedule_next(self) -> None:
        if self._unsub_timer:
            self._unsub_timer()
            self._unsub_timer = None
        now, tz = dt_util.now(), dt_util.get_default_time_zone()
        self.next_change = scheduler.next_change(self.data, now, tz)
        wake = scheduler.next_refresh(self.data, now, tz)
        if self.next_change is not None and self.next_change.when <= wake:
            wake = self.next_change.when
        self._unsub_timer = async_track_point_in_time(self.hass, self._on_timer, wake)
        self._notify()

    @callback
    def _on_timer(self, _now: datetime) -> None:
        self._unsub_timer = None
        # Teplota se posílá jen při skutečném přechodu, jinak (půlnoc, hranice dovolené beze změny
        # teploty) se jen obnoví stav entit.
        apply = self.next_change is not None and dt_util.now() >= self.next_change.when
        self.hass.async_create_task(self._async_refresh(apply=apply), f"{DOMAIN} přechod")

    async def _async_send(self, temperature: float) -> None:
        _LOGGER.debug("Nastavuji %s na %s °C", self.climate_entity, temperature)
        try:
            await self.hass.services.async_call(
                "climate",
                "set_temperature",
                {ATTR_ENTITY_ID: self.climate_entity, ATTR_TEMPERATURE: temperature},
                blocking=True,
            )
        except HomeAssistantError as err:
            _LOGGER.warning("Nepodařilo se nastavit %s na %s °C: %s", self.climate_entity, temperature, err)
