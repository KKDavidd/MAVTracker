from __future__ import annotations

import logging

import voluptuous as vol
from homeassistant import config_entries

from .const import (
    CACHE_DIR, CONF_GTFS, CONF_LINE, CONF_RT_HEADER, CONF_RT_URL, CONF_STOP,
    CONF_TL_FEED, CONF_TL_KEY, DEFAULT_TL_FEED, DOMAIN,
)
from .gtfs import async_get_gtfs, load_schedule, resolve_source

_LOGGER = logging.getLogger(__name__)


class HuLineTrackerFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors: dict[str, str] = {}
        if user_input is not None:
            if not (user_input.get(CONF_GTFS) or user_input.get(CONF_TL_KEY)):
                errors["base"] = "no_source"
            else:
                try:
                    source, params = resolve_source(user_input)
                    path = await async_get_gtfs(
                        self.hass, source,
                        self.hass.config.path(CACHE_DIR, "flow_check.zip"), params,
                    )
                    sched = await self.hass.async_add_executor_job(
                        load_schedule, path, user_input[CONF_LINE], user_input[CONF_STOP]
                    )
                except Exception:  # noqa: BLE001
                    _LOGGER.exception("GTFS load failed")
                    errors["base"] = "cannot_connect"
                else:
                    if not sched["departures"]:
                        errors["base"] = "no_departures"
                    else:
                        await self.async_set_unique_id(
                            f"{user_input[CONF_LINE]}_{user_input[CONF_STOP]}".lower()
                        )
                        self._abort_if_unique_id_configured()
                        return self.async_create_entry(
                            title=f"{user_input[CONF_LINE]} – {user_input[CONF_STOP]}",
                            data=user_input,
                        )

        d = user_input or {}
        schema = vol.Schema(
            {
                vol.Required(CONF_LINE, default=d.get(CONF_LINE, "")): str,
                vol.Required(CONF_STOP, default=d.get(CONF_STOP, "")): str,
                vol.Optional(CONF_TL_KEY, default=d.get(CONF_TL_KEY, "")): str,
                vol.Optional(CONF_TL_FEED, default=d.get(CONF_TL_FEED, DEFAULT_TL_FEED)): str,
                vol.Optional(CONF_GTFS, default=d.get(CONF_GTFS, "")): str,
                vol.Optional(CONF_RT_URL, default=d.get(CONF_RT_URL, "")): str,
                vol.Optional(CONF_RT_HEADER, default=d.get(CONF_RT_HEADER, "")): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
