"""GTFS (static) + GTFS-Realtime helpers. Everything here is blocking except async_get_gtfs."""
from __future__ import annotations

import csv
import io
import unicodedata
import zipfile
from datetime import date
from pathlib import Path

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession


def norm(s: str) -> str:
    """Lowercase + strip accents so 'Ráckeve' == 'rackeve'."""
    s = unicodedata.normalize("NFD", (s or "").casefold())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").strip()


def parse_secs(v: str | None) -> int | None:
    try:
        h, m, s = (v or "").strip().split(":")
        return int(h) * 3600 + int(m) * 60 + int(s)  # may exceed 24h
    except ValueError:
        return None


def resolve_source(cfg) -> tuple[str, dict | None]:
    """Return (url_or_path, query_params). Explicit source wins, else Transitland."""
    from .const import CONF_GTFS, CONF_TL_FEED, CONF_TL_KEY, DEFAULT_TL_FEED, TL_DOWNLOAD

    src = (cfg.get(CONF_GTFS) or "").strip()
    if src:
        return src, None
    feed = (cfg.get(CONF_TL_FEED) or DEFAULT_TL_FEED).strip()
    return TL_DOWNLOAD.format(feed=feed), {"apikey": (cfg.get(CONF_TL_KEY) or "").strip()}


async def async_get_gtfs(
    hass: HomeAssistant, source: str, dest: str, params: dict | None = None
) -> str:
    """Return a local path to the GTFS zip (downloads it if source is a URL)."""
    if not source.lower().startswith(("http://", "https://")):
        if not await hass.async_add_executor_job(Path(source).is_file):
            raise FileNotFoundError(source)
        return source

    await hass.async_add_executor_job(
        lambda: Path(dest).parent.mkdir(parents=True, exist_ok=True)
    )
    session = async_get_clientsession(hass)
    tmp = dest + ".part"
    async with session.get(
        source, params=params, timeout=aiohttp.ClientTimeout(total=900)
    ) as resp:
        resp.raise_for_status()
        fh = await hass.async_add_executor_job(open, tmp, "wb")
        try:
            async for chunk in resp.content.iter_chunked(1 << 20):
                await hass.async_add_executor_job(fh.write, chunk)
        finally:
            await hass.async_add_executor_job(fh.close)
    await hass.async_add_executor_job(Path(tmp).replace, dest)
    return dest


def load_schedule(path: str, line: str, stop_query: str) -> dict:
    """Stream the feed and keep ONLY departures for the given line at matching stops."""
    line_n = norm(line)
    stop_n = norm(stop_query)

    with zipfile.ZipFile(path) as zf:

        def rows(name: str):
            try:
                raw = zf.open(name)
            except KeyError:
                return
            with io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as txt:
                yield from csv.DictReader(txt)

        # 1) routes whose short name / id equals the line number
        routes: dict[str, str] = {}
        for r in rows("routes.txt"):
            if line_n in (norm(r.get("route_short_name")), norm(r.get("route_id"))):
                routes[r["route_id"]] = r.get("route_short_name") or r["route_id"]

        # 2) trips on those routes (or trains whose trip_short_name == line, e.g. MÁV train numbers)
        trips: dict[str, dict] = {}
        for t in rows("trips.txt"):
            by_route = t.get("route_id") in routes
            by_trip_no = norm(t.get("trip_short_name")) == line_n
            if by_route or by_trip_no:
                trips[t["trip_id"]] = {
                    "service_id": t["service_id"],
                    "headsign": t.get("trip_headsign") or "",
                    "line": routes.get(t.get("route_id")) or t.get("trip_short_name") or line,
                }

        # 3) stops matching the name (or exact stop_id)
        stops: dict[str, str] = {}
        for s in rows("stops.txt"):
            if stop_n in norm(s.get("stop_name")) or stop_n == norm(s.get("stop_id")):
                stops[s["stop_id"]] = s.get("stop_name") or s["stop_id"]

        # 4) stop_times — streamed, filtered
        departures: list[dict] = []
        if trips and stops:
            for st in rows("stop_times.txt"):
                tid = st.get("trip_id")
                if tid not in trips or st.get("stop_id") not in stops:
                    continue
                secs = parse_secs(st.get("departure_time")) or parse_secs(st.get("arrival_time"))
                if secs is None:
                    continue
                trip = trips[tid]
                departures.append(
                    {
                        "trip_id": tid,
                        "stop_id": st["stop_id"],
                        "stop": stops[st["stop_id"]],
                        "seq": int(st.get("stop_sequence") or 0),
                        "secs": secs,
                        "service_id": trip["service_id"],
                        "line": trip["line"],
                        "headsign": st.get("stop_headsign") or trip["headsign"],
                    }
                )

        # 5) service calendars (only the ones we need)
        needed = {d["service_id"] for d in departures}
        calendar: dict[str, dict] = {}
        for c in rows("calendar.txt"):
            if c["service_id"] in needed:
                calendar[c["service_id"]] = {
                    "start": c["start_date"],
                    "end": c["end_date"],
                    "days": [c[d] == "1" for d in (
                        "monday", "tuesday", "wednesday", "thursday",
                        "friday", "saturday", "sunday")],
                }
        exceptions: dict[tuple[str, str], int] = {}
        for c in rows("calendar_dates.txt"):
            if c["service_id"] in needed:
                exceptions[(c["service_id"], c["date"])] = int(c["exception_type"])

    return {
        "departures": departures,
        "calendar": calendar,
        "exceptions": exceptions,
        "trip_ids": {d["trip_id"] for d in departures},
    }


def service_active(sched: dict, service_id: str, d: date) -> bool:
    key = d.strftime("%Y%m%d")
    exc = sched["exceptions"].get((service_id, key))
    if exc == 1:
        return True
    if exc == 2:
        return False
    cal = sched["calendar"].get(service_id)
    return bool(cal and cal["start"] <= key <= cal["end"] and cal["days"][d.weekday()])


def parse_rt(data: bytes, trip_ids: set[str]) -> dict:
    """Parse a GTFS-RT TripUpdates feed, keeping only our trips."""
    from google.transit import gtfs_realtime_pb2  # lazy: installed from manifest requirements

    feed = gtfs_realtime_pb2.FeedMessage()
    feed.ParseFromString(data)
    out: dict[str, dict] = {}
    for ent in feed.entity:
        if not ent.HasField("trip_update"):
            continue
        tu = ent.trip_update
        tid = tu.trip.trip_id
        if tid not in trip_ids:
            continue
        ups = []
        for u in tu.stop_time_update:
            ev = u.departure if u.HasField("departure") else (u.arrival if u.HasField("arrival") else None)
            ups.append(
                {
                    "seq": u.stop_sequence if u.HasField("stop_sequence") else None,
                    "stop_id": u.stop_id,
                    "delay": ev.delay if ev is not None and ev.HasField("delay") else None,
                    "time": ev.time if ev is not None and ev.time else None,
                    "skipped": u.schedule_relationship == 1,  # SKIPPED
                }
            )
        out[tid] = {
            "canceled": tu.trip.schedule_relationship == 3,  # CANCELED
            "delay": tu.delay if tu.HasField("delay") else None,
            "updates": ups,
        }
    return out


def resolve_delay(dep: dict, sched_ts: float, info: dict | None) -> tuple[int | None, bool]:
    """Return (delay_seconds | None, cancelled) for one departure."""
    if info is None:
        return None, False
    if info["canceled"]:
        return None, True
    ups = info["updates"]
    exact = [u for u in ups if u["stop_id"] == dep["stop_id"]]
    if exact:
        u = exact[0]
    else:
        prev = [u for u in ups if u["seq"] is not None and u["seq"] <= dep["seq"]]
        u = prev[-1] if prev else None
    if u is None:
        return info["delay"], False
    skipped = bool(exact and u["skipped"])
    if u["delay"] is not None:
        return u["delay"], skipped
    if u["time"]:
        return int(u["time"] - sched_ts), skipped
    return info["delay"], skipped
