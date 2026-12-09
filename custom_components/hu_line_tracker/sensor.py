from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    c = hass.data[DOMAIN][entry.entry_id]
    add([NextDeparture(c, entry), DelaySensor(c, entry)])


class _Base(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry: ConfigEntry, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="MÁV / Volán (GTFS)"
        )

    @property
    def _next(self) -> dict | None:
        return next((d for d in self.coordinator.data["departures"] if not d["cancelled"]), None)


class NextDeparture(_Base):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "next_departure")

    @property
    def native_value(self):
        n = self._next
        return n["expected"] if n else None

    @property
    def extra_state_attributes(self):
        n = self._next or {}
        return {
            "line": n.get("line"),
            "headsign": n.get("headsign"),
            "stop": n.get("stop"),
            "scheduled": n["scheduled"].isoformat() if n else None,
            "delay_min": n.get("delay_min"),
            "realtime": n.get("realtime", False),
            "upcoming": [
                {
                    "time": d["expected"].strftime("%H:%M"),
                    "scheduled": d["scheduled"].strftime("%H:%M"),
                    "delay_min": d["delay_min"],
                    "headsign": d["headsign"],
                    "cancelled": d["cancelled"],
                }
                for d in self.coordinator.data["departures"][:8]
            ],
        }


class DelaySensor(_Base):
    _attr_native_unit_of_measurement = "min"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "delay")

    @property
    def native_value(self):
        n = self._next
        return n["delay_min"] if n else None
