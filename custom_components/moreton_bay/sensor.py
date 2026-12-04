"""Sensor platform for the City of Moreton Bay integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from . import MoretonBayConfigEntry
from .const import (
    DEVICE_COAST,
    DEVICE_COMMUNITY,
    DEVICE_EMERGENCY,
    DEVICE_FLOOD,
    DEVICE_PROPERTY,
    DEVICE_WASTE,
)
from .entity import MoretonBayEntity
from .models import (
    BushfireWarning,
    CoastAndWaterData,
    CommunityData,
    EmergencyData,
)
from .waste import (
    collection_type,
    next_collection_date,
    next_organics_date,
    next_recycle_date,
    this_week_bins,
)

DEVICE_NAME_WASTE = "Moreton Bay Waste"
DEVICE_NAME_EMERGENCY = "Moreton Bay Emergency"
DEVICE_NAME_FLOOD = "Moreton Bay Flood & Rain"
DEVICE_NAME_COAST = "Moreton Bay Coast & Water"
DEVICE_NAME_COMMUNITY = "Moreton Bay Community"
DEVICE_NAME_PROPERTY = "Moreton Bay Property Profile"


@dataclass(frozen=True, kw_only=True)
class MoretonBaySensorDescription[DataT](SensorEntityDescription):
    """Describe a City of Moreton Bay sensor entity."""

    device_group: str
    device_name: str
    value_fn: Callable[[DataT], StateType | date | datetime]
    attrs_fn: Callable[[DataT], dict[str, Any]] | None = None


def _today() -> date:
    """Return today's local date using Home Assistant's configured timezone."""
    return dt_util.now().date()


def _bushfire_severity_rank(level: str) -> int:
    """Rank QFD bushfire warning levels from lowest to highest severity."""
    lowered = level.lower()
    if "emergency" in lowered:
        return 3
    if "watch" in lowered:
        return 2
    if "advice" in lowered:
        return 1
    return 0


def _highest_bushfire_level(warnings: tuple[BushfireWarning, ...]) -> str | None:
    """Return the highest-severity warning level among active bushfire warnings."""
    if not warnings:
        return None
    return max(warnings, key=lambda item: _bushfire_severity_rank(item.level)).level


def _next_bin_value(data: CommunityData) -> date | None:
    """Return the next general waste collection date."""
    if data.waste is None:
        return None
    return next_collection_date(data.waste.bin_day, _today())


def _next_bin_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the next bin collection sensor."""
    if data.waste is None:
        return {
            "bin_day": None,
            "bins": [],
            "recycle_week": None,
            "days_until": None,
            "address": None,
        }
    today = _today()
    nxt = next_collection_date(data.waste.bin_day, today)
    bins = list(this_week_bins(data.waste.bin_day, data.waste.recycle_week, today))
    return {
        "bin_day": data.waste.bin_day,
        "bins": bins,
        "recycle_week": data.waste.recycle_week,
        "days_until": (nxt - today).days if nxt is not None else None,
        "address": data.waste.address,
    }


def _next_recycle_value(data: CommunityData) -> date | None:
    """Return the next recycling collection date."""
    if data.waste is None:
        return None
    return next_recycle_date(data.waste.bin_day, data.waste.recycle_week, _today())


def _next_recycle_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the next recycling collection sensor."""
    if data.waste is None:
        return {"recycle_week": None, "days_until": None}
    today = _today()
    nxt = next_recycle_date(data.waste.bin_day, data.waste.recycle_week, today)
    return {
        "recycle_week": data.waste.recycle_week,
        "days_until": (nxt - today).days if nxt is not None else None,
    }


def _next_organics_value(data: CommunityData) -> date | None:
    """Return the next garden organics collection date."""
    if data.waste is None:
        return None
    return next_organics_date(data.waste.bin_day, data.waste.recycle_week, _today())


def _next_organics_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the next garden organics collection sensor."""
    if data.waste is None:
        return {"recycle_week": None, "days_until": None}
    today = _today()
    nxt = next_organics_date(data.waste.bin_day, data.waste.recycle_week, today)
    return {
        "recycle_week": data.waste.recycle_week,
        "days_until": (nxt - today).days if nxt is not None else None,
    }


def _bin_day_value(data: CommunityData) -> str | None:
    """Return the title-cased bin collection weekday."""
    if data.waste is None or not data.waste.bin_day:
        return None
    cleaned = data.waste.bin_day.strip()
    return cleaned.title() if cleaned else None


def _bin_day_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the bin day diagnostic sensor."""
    if data.waste is None:
        return {"recycle_week": None, "address": None, "suburb": None}
    return {
        "recycle_week": data.waste.recycle_week,
        "address": data.waste.address,
        "suburb": data.waste.suburb,
    }


def _this_week_bins_value(data: CommunityData) -> str | None:
    """Return a human-readable summary of bins due on the next collection day."""
    if data.waste is None:
        return None
    bins = this_week_bins(data.waste.bin_day, data.waste.recycle_week, _today())
    return " & ".join(bins) if bins else None


def _this_week_bins_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the this-week bins sensor."""
    if data.waste is None:
        return {"bins": [], "collection_type": None}
    today = _today()
    bins = list(this_week_bins(data.waste.bin_day, data.waste.recycle_week, today))
    return {
        "bins": bins,
        "collection_type": collection_type(
            data.waste.bin_day, data.waste.recycle_week, today
        ),
    }


def _bushfire_attrs(data: EmergencyData) -> dict[str, Any]:
    """Return attributes for the bushfire warnings sensor."""
    nearest_km = min(
        (warning.distance_km for warning in data.bushfire_warnings),
        default=None,
    )
    return {
        "highest_level": _highest_bushfire_level(data.bushfire_warnings),
        "nearest_km": nearest_km,
        "warnings": [
            {
                "title": warning.title,
                "level": warning.level,
                "call_to_action": warning.call_to_action,
                "distance_km": warning.distance_km,
            }
            for warning in data.bushfire_warnings[:10]
        ],
    }


def _road_closures_attrs(data: EmergencyData) -> dict[str, Any]:
    """Return attributes for the road closures and traffic incidents sensor."""
    nearest_km = min(
        (incident.distance_km for incident in data.road_incidents),
        default=None,
    )
    return {
        "nearest_km": nearest_km,
        "incidents": [
            {
                "title": incident.title,
                "road": incident.road,
                "suburb": incident.suburb,
                "status": incident.status,
                "reason": incident.reason,
                "event_type": incident.event_type,
                "impact_type": incident.impact_type,
                "delay": incident.delay,
                "distance_km": incident.distance_km,
            }
            for incident in data.road_incidents[:15]
        ],
    }


def _open_facilities_attrs(data: EmergencyData) -> dict[str, Any]:
    """Return attributes for the open disaster facilities sensor."""
    return {
        "facilities": [
            {
                "name": facility.name,
                "type": facility.facility_type,
                "suburb": facility.suburb,
                "address": facility.address,
                "status": facility.status,
                "distance_km": facility.distance_km,
            }
            for facility in data.open_facilities
        ]
    }


def _rain_1h_attrs(data: EmergencyData) -> dict[str, Any]:
    """Return attributes for the nearest 1-hour rainfall sensor."""
    gauge = data.rain_gauge
    if gauge is None:
        return {}
    return {
        "site_name": gauge.site_name,
        "site_code": gauge.site_code,
        "suburb": gauge.suburb,
        "distance_km": gauge.distance_km,
        "rainfall_3h": gauge.rainfall_3h,
        "rainfall_6h": gauge.rainfall_6h,
        "rainfall_12h": gauge.rainfall_12h,
        "last_reading": (
            gauge.last_reading_time.isoformat() if gauge.last_reading_time else None
        ),
    }


def _rain_24h_attrs(data: EmergencyData) -> dict[str, Any]:
    """Return attributes for the nearest 24-hour rainfall sensor."""
    gauge = data.rain_gauge
    if gauge is None:
        return {}
    return {
        "site_name": gauge.site_name,
        "suburb": gauge.suburb,
        "distance_km": gauge.distance_km,
        "last_reading": (
            gauge.last_reading_time.isoformat() if gauge.last_reading_time else None
        ),
    }


def _water_level_attrs(data: EmergencyData) -> dict[str, Any]:
    """Return attributes for the nearest creek/river water-level sensor."""
    gauge = data.water_gauge
    if gauge is None:
        return {}
    return {
        "site_name": gauge.site_name,
        "suburb": gauge.suburb,
        "distance_km": gauge.distance_km,
        "minor_flood_level": gauge.minor_flood_level,
        "moderate_flood_level": gauge.moderate_flood_level,
        "major_flood_level": gauge.major_flood_level,
        "extreme_flood_level": gauge.extreme_flood_level,
        "flood_margin_m": gauge.flood_margin,
        "status_id": gauge.status_id,
        "last_reading": (
            gauge.last_reading_time.isoformat() if gauge.last_reading_time else None
        ),
    }


def _storm_tide_attrs(data: CoastAndWaterData) -> dict[str, Any]:
    """Return attributes for the storm tide level sensor."""
    tide = data.storm_tide
    if tide is None:
        return {}
    return {
        "site": tide.site,
        "predicted_m": tide.prediction,
        "residual_m": tide.residual,
        "distance_km": tide.distance_km,
        "observed_at": tide.datetime_str,
    }


def _storm_tide_residual_attrs(data: CoastAndWaterData) -> dict[str, Any]:
    """Return attributes for the storm tide residual sensor."""
    tide = data.storm_tide
    if tide is None:
        return {}
    return {
        "site": tide.site,
        "observed_at": tide.datetime_str,
    }


def _wave_height_attrs(data: CoastAndWaterData) -> dict[str, Any]:
    """Return attributes for the coastal wave height sensor."""
    buoy = data.wave_buoy
    if buoy is None:
        return {}
    return {
        "site": buoy.site,
        "hmax_m": buoy.hmax,
        "period_tp_s": buoy.tp,
        "period_tz_s": buoy.tz,
        "direction_deg": buoy.direction,
        "distance_km": buoy.distance_km,
        "observed_at": buoy.datetime_str,
    }


def _sea_temp_attrs(data: CoastAndWaterData) -> dict[str, Any]:
    """Return attributes for the sea surface temperature sensor."""
    buoy = data.wave_buoy
    if buoy is None:
        return {}
    return {
        "site": buoy.site,
        "observed_at": buoy.datetime_str,
    }


def _dam_description(dam_key: str) -> MoretonBaySensorDescription[CoastAndWaterData]:
    """Create a Seqwater dam storage percentage sensor description."""

    def _value(data: CoastAndWaterData) -> float | None:
        dam = data.dams.get(dam_key)
        return dam.percentage if dam is not None else None

    def _attrs(data: CoastAndWaterData) -> dict[str, Any]:
        dam = data.dams.get(dam_key)
        if dam is None:
            return {}
        return {
            "dam_name": dam.name,
            "source_id": dam.source_id,
        }

    return MoretonBaySensorDescription[CoastAndWaterData](
        key=f"dam_{dam_key}",
        translation_key=f"dam_{dam_key}",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        icon="mdi:water-percent",
        device_group=DEVICE_COAST,
        device_name=DEVICE_NAME_COAST,
        value_fn=_value,
        attrs_fn=_attrs,
    )


def _evac_centre_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the nearest evacuation centre sensor."""
    facility = data.nearest_evac_centre
    if facility is None:
        return {}
    return {
        "facility_type": facility.facility_type,
        "suburb": facility.suburb,
        "address": facility.address,
        "distance_km": facility.distance_km,
        "capacity": facility.capacity,
        "status": facility.status,
    }


def _dev_apps_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the nearby development applications sensor."""
    return {
        "applications": [
            {
                "app_number": app.application_number,
                "description": app.description,
                "status": app.status,
                "lodged_date": app.lodged_date,
                "type": app.app_type,
                "url": app.tracker_url,
                "distance_km": app.distance_km,
            }
            for app in data.development_applications[:10]
        ]
    }


def _capital_projects_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the nearby capital works projects sensor."""
    return {
        "projects": [
            {
                "project_id": project.project_id,
                "title": project.title,
                "type": project.project_type,
                "status": project.status,
                "distance_km": project.distance_km,
            }
            for project in data.capital_projects[:10]
        ]
    }


def _planned_burns_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the nearby planned burns sensor."""
    return {
        "burns": [
            {
                "location": burn.location,
                "proposed_year": burn.proposed_year,
                "status": burn.status,
                "distance_km": burn.distance_km,
            }
            for burn in data.planned_burns[:10]
        ]
    }


def _waste_facility_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the nearest waste facility sensor."""
    facility = data.nearest_waste_facility
    if facility is None:
        return {}
    return {
        "distance_km": facility.distance_km,
        "category": facility.amenity_type,
        "detail": facility.detail,
    }


def _dog_park_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the nearest dog park sensor."""
    park = data.nearest_dog_park
    if park is None:
        return {}
    return {
        "distance_km": park.distance_km,
        "suburb": park.suburb,
        "address": park.address,
        "more_info": park.detail,
    }


def _council_division_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the council division and hazard overlays sensor."""
    profile = data.property_profile
    if profile is None:
        return {}
    return {
        "division_id": profile.division_id,
        "suburb": profile.suburb,
        "district": profile.district,
        "postcode": profile.postcode,
        "flood_hazard": profile.flood_hazard,
        "bushfire_hazard": profile.bushfire_hazard,
        "storm_tide_hazard": profile.storm_tide_hazard,
        "overland_flow_hazard": profile.overland_flow_hazard,
        "landslide_hazard": profile.landslide_hazard,
    }


def _planning_zone_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the planning zone sensor."""
    profile = data.property_profile
    if profile is None:
        return {}
    return {
        "zone_precinct": profile.zone_precinct,
        "district": profile.district,
    }


EMERGENCY_SENSORS: tuple[MoretonBaySensorDescription[EmergencyData], ...] = (
    MoretonBaySensorDescription[EmergencyData](
        key="bushfire_warnings",
        translation_key="bushfire_warnings",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:fire-alert",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: len(data.bushfire_warnings),
        attrs_fn=_bushfire_attrs,
    ),
    MoretonBaySensorDescription[EmergencyData](
        key="road_closures",
        translation_key="road_closures",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:road-variant",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: len(data.road_incidents),
        attrs_fn=_road_closures_attrs,
    ),
    MoretonBaySensorDescription[EmergencyData](
        key="open_disaster_facilities",
        translation_key="open_disaster_facilities",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:home-alert-outline",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: len(data.open_facilities),
        attrs_fn=_open_facilities_attrs,
    ),
    MoretonBaySensorDescription[EmergencyData](
        key="nearest_rainfall_1h",
        translation_key="nearest_rainfall_1h",
        device_class=SensorDeviceClass.PRECIPITATION,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        device_group=DEVICE_FLOOD,
        device_name=DEVICE_NAME_FLOOD,
        value_fn=lambda data: data.rain_gauge.rainfall_1h if data.rain_gauge else None,
        attrs_fn=_rain_1h_attrs,
    ),
    MoretonBaySensorDescription[EmergencyData](
        key="nearest_rainfall_24h",
        translation_key="nearest_rainfall_24h",
        device_class=SensorDeviceClass.PRECIPITATION,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        device_group=DEVICE_FLOOD,
        device_name=DEVICE_NAME_FLOOD,
        value_fn=lambda data: data.rain_gauge.rainfall_24h if data.rain_gauge else None,
        attrs_fn=_rain_24h_attrs,
    ),
    MoretonBaySensorDescription[EmergencyData](
        key="nearest_water_level",
        translation_key="nearest_water_level",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        icon="mdi:waves",
        device_group=DEVICE_FLOOD,
        device_name=DEVICE_NAME_FLOOD,
        value_fn=lambda data: (
            data.water_gauge.water_level if data.water_gauge else None
        ),
        attrs_fn=_water_level_attrs,
    ),
)

COAST_SENSORS: tuple[MoretonBaySensorDescription[CoastAndWaterData], ...] = (
    MoretonBaySensorDescription[CoastAndWaterData](
        key="storm_tide_level",
        translation_key="storm_tide_level",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        icon="mdi:wave",
        device_group=DEVICE_COAST,
        device_name=DEVICE_NAME_COAST,
        value_fn=lambda data: data.storm_tide.water_level if data.storm_tide else None,
        attrs_fn=_storm_tide_attrs,
    ),
    MoretonBaySensorDescription[CoastAndWaterData](
        key="storm_tide_residual",
        translation_key="storm_tide_residual",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        icon="mdi:waves-arrow-up",
        device_group=DEVICE_COAST,
        device_name=DEVICE_NAME_COAST,
        value_fn=lambda data: data.storm_tide.residual if data.storm_tide else None,
        attrs_fn=_storm_tide_residual_attrs,
    ),
    MoretonBaySensorDescription[CoastAndWaterData](
        key="wave_height",
        translation_key="wave_height",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        icon="mdi:surfing",
        device_group=DEVICE_COAST,
        device_name=DEVICE_NAME_COAST,
        value_fn=lambda data: data.wave_buoy.hs if data.wave_buoy else None,
        attrs_fn=_wave_height_attrs,
    ),
    MoretonBaySensorDescription[CoastAndWaterData](
        key="sea_temperature",
        translation_key="sea_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        device_group=DEVICE_COAST,
        device_name=DEVICE_NAME_COAST,
        value_fn=lambda data: data.wave_buoy.sst if data.wave_buoy else None,
        attrs_fn=_sea_temp_attrs,
    ),
    _dam_description("north_pine"),
    _dam_description("sideling_creek"),
    _dam_description("wivenhoe"),
    _dam_description("somerset"),
)

COMMUNITY_SENSORS: tuple[MoretonBaySensorDescription[CommunityData], ...] = (
    MoretonBaySensorDescription[CommunityData](
        key="next_bin_collection",
        translation_key="next_bin_collection",
        device_class=SensorDeviceClass.DATE,
        icon="mdi:trash-can-outline",
        device_group=DEVICE_WASTE,
        device_name=DEVICE_NAME_WASTE,
        value_fn=_next_bin_value,
        attrs_fn=_next_bin_attrs,
    ),
    MoretonBaySensorDescription[CommunityData](
        key="next_recycling_collection",
        translation_key="next_recycling_collection",
        device_class=SensorDeviceClass.DATE,
        icon="mdi:recycle",
        device_group=DEVICE_WASTE,
        device_name=DEVICE_NAME_WASTE,
        value_fn=_next_recycle_value,
        attrs_fn=_next_recycle_attrs,
    ),
    MoretonBaySensorDescription[CommunityData](
        key="next_organics_collection",
        translation_key="next_organics_collection",
        device_class=SensorDeviceClass.DATE,
        icon="mdi:leaf",
        device_group=DEVICE_WASTE,
        device_name=DEVICE_NAME_WASTE,
        value_fn=_next_organics_value,
        attrs_fn=_next_organics_attrs,
    ),
    MoretonBaySensorDescription[CommunityData](
        key="bin_day",
        translation_key="bin_day",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:calendar-week",
        device_group=DEVICE_WASTE,
        device_name=DEVICE_NAME_WASTE,
        value_fn=_bin_day_value,
        attrs_fn=_bin_day_attrs,
    ),
    MoretonBaySensorDescription[CommunityData](
        key="this_week_bins",
        translation_key="this_week_bins",
        icon="mdi:delete-variant",
        device_group=DEVICE_WASTE,
        device_name=DEVICE_NAME_WASTE,
        value_fn=_this_week_bins_value,
        attrs_fn=_this_week_bins_attrs,
    ),
    MoretonBaySensorDescription[CommunityData](
        key="nearest_evac_centre",
        translation_key="nearest_evac_centre",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:shield-home-outline",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: (
            data.nearest_evac_centre.name if data.nearest_evac_centre else None
        ),
        attrs_fn=_evac_centre_attrs,
    ),
    MoretonBaySensorDescription[CommunityData](
        key="development_applications",
        translation_key="development_applications",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:city-variant-outline",
        device_group=DEVICE_COMMUNITY,
        device_name=DEVICE_NAME_COMMUNITY,
        value_fn=lambda data: len(data.development_applications),
        attrs_fn=_dev_apps_attrs,
    ),
    MoretonBaySensorDescription[CommunityData](
        key="capital_projects",
        translation_key="capital_projects",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:hammer-wrench",
        device_group=DEVICE_COMMUNITY,
        device_name=DEVICE_NAME_COMMUNITY,
        value_fn=lambda data: len(data.capital_projects),
        attrs_fn=_capital_projects_attrs,
    ),
    MoretonBaySensorDescription[CommunityData](
        key="planned_burns",
        translation_key="planned_burns",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:fire",
        device_group=DEVICE_COMMUNITY,
        device_name=DEVICE_NAME_COMMUNITY,
        value_fn=lambda data: len(data.planned_burns),
        attrs_fn=_planned_burns_attrs,
    ),
    MoretonBaySensorDescription[CommunityData](
        key="nearest_waste_facility",
        translation_key="nearest_waste_facility",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:dump-truck",
        device_group=DEVICE_COMMUNITY,
        device_name=DEVICE_NAME_COMMUNITY,
        value_fn=lambda data: (
            data.nearest_waste_facility.name if data.nearest_waste_facility else None
        ),
        attrs_fn=_waste_facility_attrs,
    ),
    MoretonBaySensorDescription[CommunityData](
        key="nearest_dog_park",
        translation_key="nearest_dog_park",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:dog-side",
        device_group=DEVICE_COMMUNITY,
        device_name=DEVICE_NAME_COMMUNITY,
        value_fn=lambda data: (
            data.nearest_dog_park.name if data.nearest_dog_park else None
        ),
        attrs_fn=_dog_park_attrs,
    ),
    MoretonBaySensorDescription[CommunityData](
        key="council_division",
        translation_key="council_division",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:map-marker-radius",
        device_group=DEVICE_PROPERTY,
        device_name=DEVICE_NAME_PROPERTY,
        value_fn=lambda data: (
            data.property_profile.division if data.property_profile else None
        ),
        attrs_fn=_council_division_attrs,
    ),
    MoretonBaySensorDescription[CommunityData](
        key="planning_zone",
        translation_key="planning_zone",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:home-city-outline",
        device_group=DEVICE_PROPERTY,
        device_name=DEVICE_NAME_PROPERTY,
        value_fn=lambda data: (
            data.property_profile.planning_zone if data.property_profile else None
        ),
        attrs_fn=_planning_zone_attrs,
    ),
)


class MoretonBaySensor[DataT](
    MoretonBayEntity[DataUpdateCoordinator[DataT]], SensorEntity
):
    """Coordinator-backed sensor entity for City of Moreton Bay."""

    entity_description: MoretonBaySensorDescription[DataT]

    def __init__(
        self,
        coordinator: DataUpdateCoordinator[DataT],
        entry_id: str,
        description: MoretonBaySensorDescription[DataT],
    ) -> None:
        """Initialise the sensor from its entity description."""
        super().__init__(
            coordinator=coordinator,
            entry_id=entry_id,
            group_key=description.device_group,
            device_name=description.device_name,
            unique_suffix=description.key,
        )
        self.entity_description = description

    @property
    def native_value(self) -> StateType | date | datetime:
        """Return the sensor value from coordinator data."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra state attributes for the sensor."""
        if self.coordinator.data is None or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MoretonBayConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up City of Moreton Bay sensor entities from a config entry."""
    runtime = entry.runtime_data
    entities: list[SensorEntity] = [
        *(
            MoretonBaySensor(runtime.emergency, entry.entry_id, desc)
            for desc in EMERGENCY_SENSORS
        ),
        *(
            MoretonBaySensor(runtime.coast, entry.entry_id, desc)
            for desc in COAST_SENSORS
        ),
        *(
            MoretonBaySensor(runtime.community, entry.entry_id, desc)
            for desc in COMMUNITY_SENSORS
        ),
    ]
    async_add_entities(entities)
