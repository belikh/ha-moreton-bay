"""Binary sensor platform for the City of Moreton Bay integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from . import MoretonBayConfigEntry
from .const import (
    DEVICE_EMERGENCY,
    DEVICE_FLOOD,
    DEVICE_HOLIDAYS,
    DEVICE_WASTE,
)
from .entity import MoretonBayEntity
from .models import CommunityData, EmergencyData, HolidayEvent
from .waste import (
    organics_out_tonight,
    put_bins_out_tonight,
    recycling_out_tonight,
)

DEVICE_NAME_WASTE = "Moreton Bay Waste"
DEVICE_NAME_EMERGENCY = "Moreton Bay Emergency"
DEVICE_NAME_FLOOD = "Moreton Bay Flood & Rain"
DEVICE_NAME_HOLIDAYS = "Moreton Bay Holidays"


@dataclass(frozen=True, kw_only=True)
class MoretonBayBinarySensorDescription[DataT](BinarySensorEntityDescription):
    """Describe a City of Moreton Bay binary sensor entity."""

    device_group: str
    device_name: str
    is_on_fn: Callable[[DataT], bool | None]
    attrs_fn: Callable[[DataT], dict[str, Any]] | None = None


def _today() -> date:
    """Return today's local date using Home Assistant's configured timezone."""
    return dt_util.now().date()


def _waste_attrs(data: CommunityData) -> dict[str, Any]:
    """Return common waste attributes for bin-night binary sensors."""
    if data.waste is None:
        return {"bin_day": None, "recycle_week": None, "address": None}
    return {
        "bin_day": data.waste.bin_day,
        "recycle_week": data.waste.recycle_week,
        "address": data.waste.address,
    }


def _active_public_holiday(
    events: tuple[HolidayEvent, ...], today: date
) -> HolidayEvent | None:
    """Return the active QLD public holiday on *today*, if any."""
    for event in events:
        if event.start_date == today or (event.start_date <= today < event.end_date):
            return event
    return None


def _next_holiday_after(
    events: tuple[HolidayEvent, ...], today: date
) -> HolidayEvent | None:
    """Return the earliest holiday event starting strictly after *today*."""
    upcoming = [event for event in events if event.start_date > today]
    if not upcoming:
        return None
    return min(upcoming, key=lambda event: event.start_date)


def _public_holiday_is_on(data: CommunityData) -> bool:
    """Return True if today is a Queensland public holiday."""
    return _active_public_holiday(data.public_holidays, _today()) is not None


def _public_holiday_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the QLD public holiday binary sensor."""
    today = _today()
    active = _active_public_holiday(data.public_holidays, today)
    nxt = _next_holiday_after(data.public_holidays, today)
    return {
        "holiday_name": active.name if active is not None else None,
        "next_holiday": nxt.name if nxt is not None else None,
        "next_holiday_date": nxt.start_date.isoformat() if nxt is not None else None,
    }


def _active_school_holiday(
    events: tuple[HolidayEvent, ...], today: date
) -> HolidayEvent | None:
    """Return the active QLD school holiday period covering *today*, if any."""
    for event in events:
        if event.start_date <= today <= event.end_date:
            return event
    return None


def _school_holiday_is_on(data: CommunityData) -> bool:
    """Return True if today falls within Queensland state school holidays."""
    return _active_school_holiday(data.school_holidays, _today()) is not None


def _school_holiday_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the QLD school holidays binary sensor."""
    today = _today()
    active = _active_school_holiday(data.school_holidays, today)
    nxt = _next_holiday_after(data.school_holidays, today)
    return {
        "current_period": active.name if active is not None else None,
        "next_holiday_name": nxt.name if nxt is not None else None,
        "next_holiday_start": nxt.start_date.isoformat() if nxt is not None else None,
    }


EMERGENCY_BINARY_SENSORS: tuple[
    MoretonBayBinarySensorDescription[EmergencyData], ...
] = (
    MoretonBayBinarySensorDescription[EmergencyData](
        key="bushfire_warning_nearby",
        translation_key="bushfire_warning_nearby",
        device_class=BinarySensorDeviceClass.SAFETY,
        icon="mdi:fire-alert",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        is_on_fn=lambda data: bool(data.bushfire_warnings),
    ),
    MoretonBayBinarySensorDescription[EmergencyData](
        key="flooded_roads_nearby",
        translation_key="flooded_roads_nearby",
        device_class=BinarySensorDeviceClass.PROBLEM,
        icon="mdi:road-variant",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        is_on_fn=lambda data: bool(data.road_incidents),
    ),
    MoretonBayBinarySensorDescription[EmergencyData](
        key="disaster_facilities_open",
        translation_key="disaster_facilities_open",
        device_class=BinarySensorDeviceClass.SAFETY,
        icon="mdi:home-alert-outline",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        is_on_fn=lambda data: bool(data.open_facilities),
    ),
    MoretonBayBinarySensorDescription[EmergencyData](
        key="local_flood_alert",
        translation_key="local_flood_alert",
        device_class=BinarySensorDeviceClass.SAFETY,
        icon="mdi:home-flood",
        device_group=DEVICE_FLOOD,
        device_name=DEVICE_NAME_FLOOD,
        is_on_fn=lambda data: bool(
            data.water_gauge and data.water_gauge.is_flood_alert
        ),
    ),
)

COMMUNITY_BINARY_SENSORS: tuple[
    MoretonBayBinarySensorDescription[CommunityData], ...
] = (
    MoretonBayBinarySensorDescription[CommunityData](
        key="put_bins_out_tonight",
        translation_key="put_bins_out_tonight",
        icon="mdi:trash-can-outline",
        device_group=DEVICE_WASTE,
        device_name=DEVICE_NAME_WASTE,
        is_on_fn=lambda data: put_bins_out_tonight(
            data.waste.bin_day if data.waste else None, _today()
        ),
        attrs_fn=_waste_attrs,
    ),
    MoretonBayBinarySensorDescription[CommunityData](
        key="recycling_out_tonight",
        translation_key="recycling_out_tonight",
        icon="mdi:recycle",
        device_group=DEVICE_WASTE,
        device_name=DEVICE_NAME_WASTE,
        is_on_fn=lambda data: recycling_out_tonight(
            data.waste.bin_day if data.waste else None,
            data.waste.recycle_week if data.waste else None,
            _today(),
        ),
        attrs_fn=_waste_attrs,
    ),
    MoretonBayBinarySensorDescription[CommunityData](
        key="organics_out_tonight",
        translation_key="organics_out_tonight",
        icon="mdi:leaf",
        device_group=DEVICE_WASTE,
        device_name=DEVICE_NAME_WASTE,
        is_on_fn=lambda data: organics_out_tonight(
            data.waste.bin_day if data.waste else None,
            data.waste.recycle_week if data.waste else None,
            _today(),
        ),
        attrs_fn=_waste_attrs,
    ),
    MoretonBayBinarySensorDescription[CommunityData](
        key="qld_public_holiday",
        translation_key="qld_public_holiday",
        icon="mdi:calendar-star",
        device_group=DEVICE_HOLIDAYS,
        device_name=DEVICE_NAME_HOLIDAYS,
        is_on_fn=_public_holiday_is_on,
        attrs_fn=_public_holiday_attrs,
    ),
    MoretonBayBinarySensorDescription[CommunityData](
        key="qld_school_holidays",
        translation_key="qld_school_holidays",
        icon="mdi:school-outline",
        device_group=DEVICE_HOLIDAYS,
        device_name=DEVICE_NAME_HOLIDAYS,
        is_on_fn=_school_holiday_is_on,
        attrs_fn=_school_holiday_attrs,
    ),
)


class MoretonBayBinarySensor[DataT](
    MoretonBayEntity[DataUpdateCoordinator[DataT]], BinarySensorEntity
):
    """Coordinator-backed binary sensor entity for City of Moreton Bay."""

    entity_description: MoretonBayBinarySensorDescription[DataT]

    def __init__(
        self,
        coordinator: DataUpdateCoordinator[DataT],
        entry_id: str,
        description: MoretonBayBinarySensorDescription[DataT],
    ) -> None:
        """Initialise the binary sensor from its entity description."""
        super().__init__(
            coordinator=coordinator,
            entry_id=entry_id,
            group_key=description.device_group,
            device_name=description.device_name,
            unique_suffix=description.key,
        )
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        """Return True if the binary sensor condition is active."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.is_on_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra state attributes for the binary sensor."""
        if self.coordinator.data is None or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MoretonBayConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up City of Moreton Bay binary sensor entities from a config entry."""
    runtime = entry.runtime_data
    entities: list[BinarySensorEntity] = [
        *(
            MoretonBayBinarySensor(runtime.emergency, entry.entry_id, desc)
            for desc in EMERGENCY_BINARY_SENSORS
        ),
        *(
            MoretonBayBinarySensor(runtime.community, entry.entry_id, desc)
            for desc in COMMUNITY_BINARY_SENSORS
        ),
    ]
    async_add_entities(entities)
