"""Actions (services) for automations and scripts."""

from __future__ import annotations

from datetime import datetime, time, timedelta

from homeassistant.components.climate import DOMAIN as CLIMATE_DOMAIN
from homeassistant.const import ATTR_ENTITY_ID, ATTR_TEMPERATURE
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_extract_entity_ids
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import (
    DOMAIN,
    MANUAL_HOLD,
    MANUAL_NEXT_BLOCK,
    MANUAL_TIMER,
    PROFILE_AWAY,
    PROFILE_HOME,
    SERVICE_GET_SCHEDULE,
    SERVICE_RESUME_SCHEDULE,
    SERVICE_SET_MANUAL_TEMPERATURE,
    SERVICE_SET_SCHEDULE,
    UNTIL_NEXT_BLOCK,
    UNTIL_OPTIONS,
    UNTIL_RESTORED,
)
from .engine import ScheduleEngine
from .models import default_room, week_from_dict

GET_SCHEDULE_SCHEMA = vol.Schema({vol.Required(ATTR_ENTITY_ID): cv.entity_domain(CLIMATE_DOMAIN)})
SET_SCHEDULE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ENTITY_ID): cv.entity_domain(CLIMATE_DOMAIN),
        vol.Optional("enabled"): cv.boolean,
        vol.Optional(PROFILE_HOME): dict,
        vol.Optional(PROFILE_AWAY): dict,
    }
)

ATTR_HEATING_OFF = "heating_off"
ATTR_DURATION = "duration"
ATTR_END_TIME = "end_time"
ATTR_UNTIL = "until"

SET_MANUAL_TEMPERATURE_SCHEMA = vol.All(
    cv.make_entity_service_schema(
        {
            vol.Exclusive(ATTR_TEMPERATURE, "setpoint"): vol.Coerce(float),
            vol.Exclusive(ATTR_HEATING_OFF, "setpoint"): cv.boolean,
            # At most one way to say how long it lasts; none: the room's setting.
            vol.Exclusive(ATTR_DURATION, "end"): vol.All(cv.time_period, cv.positive_timedelta),
            vol.Exclusive(ATTR_END_TIME, "end"): vol.Any(cv.datetime, cv.time),
            vol.Exclusive(ATTR_UNTIL, "end"): vol.In(UNTIL_OPTIONS),
        }
    ),
    cv.has_at_least_one_key(ATTR_TEMPERATURE, ATTR_HEATING_OFF),
)

_UNTIL_MODES = {UNTIL_NEXT_BLOCK: MANUAL_NEXT_BLOCK, UNTIL_RESTORED: MANUAL_HOLD}


def manual_end(data: dict) -> tuple[str | None, datetime | None]:
    """Return the mode and end time a set_manual_temperature call asks for."""
    now = dt_util.now()
    if (duration := data.get(ATTR_DURATION)) is not None:
        return MANUAL_TIMER, now + duration
    if (end_time := data.get(ATTR_END_TIME)) is not None:
        if isinstance(end_time, time):
            # The next time the clock shows this time: today or tomorrow.
            end = datetime.combine(now.date(), end_time, tzinfo=now.tzinfo)
            if end <= now:
                end += timedelta(days=1)
        else:
            end = (
                dt_util.as_local(end_time)
                if end_time.tzinfo
                else end_time.replace(tzinfo=now.tzinfo)
            )
        return MANUAL_TIMER, end
    if (until := data.get(ATTR_UNTIL)) is not None:
        return _UNTIL_MODES[until], None
    return None, None


def get_engine(hass: HomeAssistant) -> ScheduleEngine:
    """Return the engine of the loaded config entry."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
    return entries[0].runtime_data


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's actions."""

    async def resume_schedule(call: ServiceCall) -> None:
        engine = get_engine(hass)
        for entity_id in await async_extract_entity_ids(call):
            await engine.async_resume(entity_id)

    async def get_schedule(call: ServiceCall) -> ServiceResponse:
        engine = get_engine(hass)
        entity_id = call.data[ATTR_ENTITY_ID]
        if (room := engine.store.rooms.get(entity_id)) is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="room_not_found",
                translation_placeholders={"entity_id": entity_id},
            )
        # Only the schedule, in the shape set_schedule takes.
        data = room.as_dict()
        return {
            "entity_id": data["entity_id"],
            "enabled": data["enabled"],
            PROFILE_HOME: data[PROFILE_HOME],
            PROFILE_AWAY: data[PROFILE_AWAY],
            "unit": engine.store.unit,
        }

    async def set_schedule(call: ServiceCall) -> None:
        engine = get_engine(hass)
        entity_id = call.data[ATTR_ENTITY_ID]
        try:
            weeks = {
                profile: week_from_dict(call.data[profile])
                for profile in (PROFILE_HOME, PROFILE_AWAY)
                if profile in call.data
            }
        except vol.Invalid as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_schedule",
                translation_placeholders={"error": str(err)},
            ) from err
        if entity_id not in engine.store.rooms:
            room = default_room(entity_id, engine.store.unit)
            room.enabled = call.data.get("enabled", True)
            room.home = weeks.get(PROFILE_HOME, room.home)
            room.away = weeks.get(PROFILE_AWAY, room.away)
            await engine.async_set_room(room)
            return
        await engine.async_update_room(
            entity_id,
            enabled=call.data.get("enabled"),
            home=weeks.get(PROFILE_HOME),
            away=weeks.get(PROFILE_AWAY),
        )

    async def set_manual_temperature(call: ServiceCall) -> None:
        engine = get_engine(hass)
        temperature = None if call.data.get(ATTR_HEATING_OFF) else call.data.get(ATTR_TEMPERATURE)
        if temperature is None and not call.data.get(ATTR_HEATING_OFF):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="no_temperature"
            )
        mode, end = manual_end(call.data)
        for entity_id in await async_extract_entity_ids(call):
            await engine.async_set_manual(entity_id, temperature, mode, end)

    hass.services.async_register(DOMAIN, SERVICE_RESUME_SCHEDULE, resume_schedule)
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_MANUAL_TEMPERATURE,
        set_manual_temperature,
        schema=SET_MANUAL_TEMPERATURE_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_SCHEDULE,
        get_schedule,
        schema=GET_SCHEDULE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_SCHEDULE, set_schedule, schema=SET_SCHEDULE_SCHEMA
    )
