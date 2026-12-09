from __future__ import annotations

import logging
from datetime import datetime, time, timedelta, timezone

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import CACHE_DIR, CONF_LINE, CONF_RT_HEADER, CONF_RT_URL, CONF_STOP, DOMAIN
from .gtfs import (
    async_get_gtfs, load_schedule, parse_rt, resolve_delay, resolve_source, service_active,
)

_LOGGER = logging.getLogger(__name__)
STATIC_MAX_AGE = timedelta(hours=24)


class LineCoordinator(DataUpdateCoordinator):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=60))
        self.entry = entry
        self.schedule: dict | None = None
        self._loaded: datetime | None = None

    async def _async_update_data(self) -> dict:
        cfg = self.entry.data
        now = dt_util.now()

        if self.schedule is None or self._loaded is None or now - self._loaded > STATIC_MAX_AGE:
            try:
                source, params = resolve_source(cfg)
                path = await async_get_gtfs(
                    self.hass,
                    source,
                    self.hass.config.path(CACHE_DIR, f"{self.entry.entry_id}.zip"),
                    params,
                )
                self.schedule = await self.hass.async_add_executor_job(
                    load_schedule, path, cfg[CONF_LINE], cfg[CONF_STOP]
                )
                self._loaded = now
            except Exception as err:  # noqa: BLE001
                if self.schedule is None:
                    raise UpdateFailed(f"Cannot load GTFS: {err}") from err
                _LOGGER.warning("GTFS refresh failed, using old data: %s", err)
                self._loaded = now - STATIC_MAX_AGE + timedelta(hours=1)  # retry in 1h

        rt: dict = {}
        if cfg.get(CONF_RT_URL):
            try:
                rt = await self._fetch_rt(cfg)
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Realtime fetch failed, showing timetable only: %s", err)

        return {"departures": self._build(now, rt), "realtime": bool(rt)}

    async def _fetch_rt(self, cfg) -> dict:
        headers = {}
        raw = cfg.get(CONF_RT_HEADER)
        if raw and ":" in raw:
            k, v = raw.split(":", 1)
            headers[k.strip()] = v.strip()
        session = async_get_clientsession(self.hass)
        async with session.get(
            cfg[CONF_RT_URL], headers=headers, timeout=aiohttp.ClientTimeout(total=30)
        ) as resp:
            resp.raise_for_status()
            data = await resp.read()
        return await self.hass.async_add_executor_job(parse_rt, data, self.schedule["trip_ids"])

    def _build(self, now: datetime, rt: dict) -> list[dict]:
        tz = now.tzinfo
        out: list[dict] = []
        for off in (-1, 0, 1):  # yesterday's service can run past midnight
            d = (now + timedelta(days=off)).date()
            # GTFS: times count from "noon minus 12h" of the service day
            base = datetime.combine(d, time(12), tzinfo=tz).astimezone(timezone.utc) - timedelta(hours=12)
            for dep in self.schedule["departures"]:
                if not service_active(self.schedule, dep["service_id"], d):
                    continue
                sdt = (base + timedelta(seconds=dep["secs"])).astimezone(tz)
                delay, cancelled = None, False
                if abs((sdt - now).total_seconds()) < 6 * 3600:  # RT only describes the current run
                    delay, cancelled = resolve_delay(dep, sdt.timestamp(), rt.get(dep["trip_id"]))
                exp = sdt + timedelta(seconds=delay or 0)
                if exp < now - timedelta(minutes=1):
                    continue
                out.append(
                    {
                        "line": dep["line"],
                        "headsign": dep["headsign"],
                        "stop": dep["stop"],
                        "scheduled": sdt,
                        "expected": exp,
                        "delay_min": round(delay / 60) if delay is not None else None,
                        "cancelled": cancelled,
                        "realtime": delay is not None,
                    }
                )
        out.sort(key=lambda x: x["expected"])
        return out[:10]
