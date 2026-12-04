"""Domain data models for the City of Moreton Bay integration."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .client import MoretonBayClient
    from .coordinator import (
        CoastAndWaterCoordinator,
        CommunityCoordinator,
        EmergencyCoordinator,
    )


@dataclass(frozen=True)
class WasteProperty:
    """Waste collection metadata for a single Moreton Bay property."""

    address: str
    bin_day: str | None = None
    recycle_week: str | None = None
    suburb: str | None = None
    road: str | None = None
    house_no: str | None = None
    unit_no: str | None = None
    lot_plan: str | None = None


@dataclass(frozen=True)
class WasteEvent:
    """One scheduled waste collection event for calendar display."""

    start_date: date
    end_date: date
    summary: str
    description: str
    bins: tuple[str, ...]


@dataclass(frozen=True)
class RainGauge:
    """Nearest live Council rainfall telemetry gauge."""

    site_name: str
    site_code: str | None
    suburb: str | None
    latitude: float
    longitude: float
    distance_km: float
    rainfall_1h: float | None = None
    rainfall_3h: float | None = None
    rainfall_6h: float | None = None
    rainfall_12h: float | None = None
    rainfall_24h: float | None = None
    last_reading_time: datetime | None = None


@dataclass(frozen=True)
class WaterLevelGauge:
    """Nearest live Council creek/river water-level telemetry gauge."""

    site_name: str
    suburb: str | None
    latitude: float
    longitude: float
    distance_km: float
    water_level: float | None = None
    minor_flood_level: float | None = None
    moderate_flood_level: float | None = None
    major_flood_level: float | None = None
    extreme_flood_level: float | None = None
    status_id: int | None = None
    is_flood_alert: bool = False
    flood_margin: float | None = None
    last_reading_time: datetime | None = None


@dataclass(frozen=True)
class BushfireWarning:
    """Active Queensland Fire Department bushfire warning."""

    unique_id: str
    title: str
    level: str
    call_to_action: str | None
    text: str | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class RoadIncident:
    """Local road closure or QLDTraffic road condition incident."""

    incident_id: str
    source: str
    title: str
    road: str | None
    suburb: str | None
    status: str | None
    reason: str | None
    event_type: str | None
    impact_type: str | None
    delay: str | None
    description: str | None
    advice: str | None
    latitude: float
    longitude: float
    distance_km: float
    last_updated: str | None = None


@dataclass(frozen=True)
class DisasterFacility:
    """Disaster facility, evacuation centre, sandbag station, or refuge."""

    name: str
    facility_type: str | None
    suburb: str | None
    address: str | None
    status: str | None
    capacity: str | None
    details: str | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class StormTideReading:
    """Latest QLD DESI storm tide reading for a Moreton Bay site."""

    site: str
    datetime_str: str
    water_level: float | None
    prediction: float | None
    residual: float | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class WaveBuoyReading:
    """Latest QLD DESI coastal wave buoy reading."""

    site: str
    datetime_str: str
    hs: float | None
    hmax: float | None
    tp: float | None
    tz: float | None
    sst: float | None
    direction: float | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class DamLevel:
    """Seqwater dam storage level percentage."""

    key: str
    name: str
    percentage: float
    source_id: str | None = None


@dataclass(frozen=True)
class HolidayEvent:
    """Queensland public holiday or state school holiday period."""

    name: str
    start_date: date
    end_date: date
    kind: str
    description: str = ""


@dataclass(frozen=True)
class DevelopmentApplication:
    """Nearby Council development application."""

    application_number: str
    description: str | None
    status: str | None
    lodged_date: str | None
    app_type: str | None
    tracker_url: str | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class CapitalProject:
    """Nearby Council capital works project."""

    project_id: str
    title: str
    project_type: str | None
    status: str | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class PlannedBurn:
    """Nearby Council planned burn."""

    location: str
    status: str | None
    proposed_year: str | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class PropertyProfile:
    """Static spatial property profile and planning hazard overlays."""

    division: str | None = None
    division_id: str | None = None
    suburb: str | None = None
    district: str | None = None
    postcode: str | None = None
    planning_zone: str | None = None
    zone_precinct: str | None = None
    lot_plan: str | None = None
    flood_hazard: str | None = None
    bushfire_hazard: str | None = None
    storm_tide_hazard: str | None = None
    overland_flow_hazard: str | None = None
    landslide_hazard: str | None = None


@dataclass(frozen=True)
class NearbyAmenity:
    """Nearest local Council amenity (waste facility, dog park, etc.)."""

    name: str
    amenity_type: str | None
    suburb: str | None
    address: str | None
    detail: str | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class EmergencyData:
    """Aggregated fast-cadence emergency and telemetry data."""

    rain_gauge: RainGauge | None = None
    water_gauge: WaterLevelGauge | None = None
    bushfire_warnings: tuple[BushfireWarning, ...] = ()
    road_incidents: tuple[RoadIncident, ...] = ()
    open_facilities: tuple[DisasterFacility, ...] = ()


@dataclass(frozen=True)
class CoastAndWaterData:
    """Aggregated coastal tide, wave buoy, and Seqwater dam data."""

    storm_tide: StormTideReading | None = None
    wave_buoy: WaveBuoyReading | None = None
    dams: dict[str, DamLevel] = field(default_factory=dict)


@dataclass(frozen=True)
class CommunityData:
    """Aggregated slow-cadence waste, community, property, and holiday data."""

    waste: WasteProperty | None = None
    development_applications: tuple[DevelopmentApplication, ...] = ()
    capital_projects: tuple[CapitalProject, ...] = ()
    planned_burns: tuple[PlannedBurn, ...] = ()
    property_profile: PropertyProfile | None = None
    nearest_evac_centre: DisasterFacility | None = None
    nearest_waste_facility: NearbyAmenity | None = None
    nearest_dog_park: NearbyAmenity | None = None
    public_holidays: tuple[HolidayEvent, ...] = ()
    school_holidays: tuple[HolidayEvent, ...] = ()


@dataclass
class MoretonBayRuntimeData:
    """Runtime data stored on the Home Assistant config entry."""

    client: MoretonBayClient
    emergency: EmergencyCoordinator
    coast: CoastAndWaterCoordinator
    community: CommunityCoordinator
