"""Shared pytest fixtures for the City of Moreton Bay integration tests."""

from __future__ import annotations

from datetime import UTC, date, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.moreton_bay.client import MoretonBayClient
from custom_components.moreton_bay.const import (
    CONF_ADDRESS,
    CONF_BUSHFIRE_RADIUS_KM,
    CONF_RADIUS_KM,
    CONF_ZONE,
    DEFAULT_BUSHFIRE_RADIUS_KM,
    DEFAULT_RADIUS_KM,
    DEFAULT_ZONE,
    DOMAIN,
)
from custom_components.moreton_bay.models import (
    BushfireWarning,
    CapitalProject,
    CoastAndWaterData,
    CommunityData,
    DamLevel,
    DevelopmentApplication,
    DisasterFacility,
    EmergencyData,
    HolidayEvent,
    NearbyAmenity,
    PlannedBurn,
    PropertyProfile,
    RainGauge,
    RoadIncident,
    StormTideReading,
    WasteProperty,
    WaterLevelGauge,
    WaveBuoyReading,
)

REDCLIFFE_LAT = -27.2297
REDCLIFFE_LON = 153.1125
SAMPLE_ADDRESS = "10 ANZAC AVENUE REDCLIFFE"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading custom_components in every Home Assistant test."""
    return


@pytest.fixture
def setup_home_zone(hass: HomeAssistant) -> None:
    """Register zone.home at Redcliffe coordinates."""
    hass.states.async_set(
        DEFAULT_ZONE,
        "0",
        {
            "latitude": REDCLIFFE_LAT,
            "longitude": REDCLIFFE_LON,
            "radius": 100,
            "friendly_name": "Home",
        },
    )


@pytest.fixture
def sample_waste_property() -> WasteProperty:
    """Return a realistic Redcliffe WasteProperty."""
    return WasteProperty(
        address=SAMPLE_ADDRESS,
        bin_day="TUESDAY",
        recycle_week="WEEK 1",
        suburb="REDCLIFFE",
        road="ANZAC AVENUE",
        house_no="10",
        unit_no=None,
        lot_plan="12/RP123456",
    )


@pytest.fixture
def sample_emergency_data() -> EmergencyData:
    """Return populated EmergencyData covering all emergency & flood sensors."""
    reading_time = datetime(2026, 4, 14, 2, 0, tzinfo=UTC)
    return EmergencyData(
        rain_gauge=RainGauge(
            site_name="Redcliffe Alert",
            site_code="540123",
            suburb="Redcliffe",
            latitude=-27.2301,
            longitude=153.1130,
            distance_km=0.07,
            rainfall_1h=4.2,
            rainfall_3h=10.5,
            rainfall_6h=15.0,
            rainfall_12h=22.4,
            rainfall_24h=35.8,
            last_reading_time=reading_time,
        ),
        water_gauge=WaterLevelGauge(
            site_name="Hays Inlet",
            suburb="Clontarf",
            latitude=-27.2550,
            longitude=153.0700,
            distance_km=5.05,
            water_level=2.15,
            minor_flood_level=2.0,
            moderate_flood_level=2.8,
            major_flood_level=3.5,
            extreme_flood_level=4.2,
            status_id=2,
            is_flood_alert=True,
            flood_margin=-0.15,
            last_reading_time=reading_time,
        ),
        bushfire_warnings=(
            BushfireWarning(
                unique_id="qfd-001",
                title="Bushfire Advice - Narangba",
                level="Advice",
                call_to_action="Stay informed",
                text="Smoke may affect nearby areas.",
                latitude=-27.2000,
                longitude=152.9600,
                distance_km=15.4,
            ),
            BushfireWarning(
                unique_id="qfd-002",
                title="Watch and Act - Caboolture",
                level="Watch and Act",
                call_to_action="Prepare to leave",
                text="Fast moving grass fire.",
                latitude=-27.0850,
                longitude=152.9500,
                distance_km=22.8,
            ),
        ),
        road_incidents=(
            RoadIncident(
                incident_id="road-101",
                source="council",
                title="Anzac Ave Flooding",
                road="Anzac Avenue",
                suburb="Redcliffe",
                status="Closed",
                reason="Flooding",
                event_type="Flooding",
                impact_type="Road Closed",
                delay="15 mins",
                description="Water over road",
                advice="Use alternate route",
                latitude=-27.2310,
                longitude=153.1100,
                distance_km=0.29,
                last_updated="2026-04-14T02:00:00+00:00",
            ),
        ),
        open_facilities=(
            DisasterFacility(
                name="Redcliffe Showgrounds Sandbag Station",
                facility_type="Sandbag Station",
                suburb="Redcliffe",
                address="Scarborough Rd, Redcliffe",
                status="Open",
                capacity="Available",
                details="BYO shovel",
                latitude=-27.2240,
                longitude=153.1060,
                distance_km=0.90,
            ),
        ),
    )


@pytest.fixture
def sample_coast_data() -> CoastAndWaterData:
    """Return populated CoastAndWaterData covering tide, wave buoy, and 4 dams."""
    return CoastAndWaterData(
        storm_tide=StormTideReading(
            site="Scarborough",
            datetime_str="2026-04-14 12:00:00",
            water_level=1.62,
            prediction=1.48,
            residual=0.14,
            latitude=-27.1975,
            longitude=153.1078,
            distance_km=3.61,
        ),
        wave_buoy=WaveBuoyReading(
            site="North Moreton Bay",
            datetime_str="2026-04-14 12:00:00",
            hs=0.85,
            hmax=1.42,
            tp=6.5,
            tz=4.2,
            sst=24.3,
            direction=110.0,
            latitude=-27.1670,
            longitude=153.2330,
            distance_km=13.8,
        ),
        dams={
            "north_pine": DamLevel(
                key="north_pine",
                name="North Pine Dam",
                percentage=86.4,
                source_id="101",
            ),
            "sideling_creek": DamLevel(
                key="sideling_creek",
                name="Sideling Creek Dam",
                percentage=92.1,
                source_id="102",
            ),
            "wivenhoe": DamLevel(
                key="wivenhoe",
                name="Wivenhoe Dam",
                percentage=74.8,
                source_id="103",
            ),
            "somerset": DamLevel(
                key="somerset",
                name="Somerset Dam",
                percentage=81.2,
                source_id="104",
            ),
        },
    )


@pytest.fixture
def sample_community_data(sample_waste_property: WasteProperty) -> CommunityData:
    """Return populated CommunityData covering waste, community, property, holidays."""
    return CommunityData(
        waste=sample_waste_property,
        development_applications=(
            DevelopmentApplication(
                application_number="DA/2026/00123",
                description="Material Change of Use - Townhouses",
                status="Under Assessment",
                lodged_date="2026-03-20T00:00:00+00:00",
                app_type="MCU",
                tracker_url="https://example.invalid/da/123",
                latitude=-27.2280,
                longitude=153.1110,
                distance_km=0.24,
            ),
        ),
        capital_projects=(
            CapitalProject(
                project_id="CP-42",
                title="Redcliffe Foreshore Upgrade",
                project_type="Parks & Open Space",
                status="In Construction",
                latitude=-27.2270,
                longitude=153.1150,
                distance_km=0.39,
            ),
        ),
        planned_burns=(
            PlannedBurn(
                location="Hays Inlet Conservation Area",
                status="Scheduled",
                proposed_year="2026",
                latitude=-27.2500,
                longitude=153.0800,
                distance_km=3.92,
            ),
        ),
        property_profile=PropertyProfile(
            division="Division 6",
            division_id="6",
            suburb="REDCLIFFE",
            district="Redcliffe",
            postcode="4020",
            planning_zone="General Residential",
            zone_precinct="Next Generation Neighbourhood",
            lot_plan="12/RP123456",
            flood_hazard="Low",
            bushfire_hazard="None",
            storm_tide_hazard="Medium",
            overland_flow_hazard="None",
            landslide_hazard="None",
        ),
        nearest_evac_centre=DisasterFacility(
            name="Redcliffe Cultural Centre",
            facility_type="Evacuation Centre",
            suburb="Redcliffe",
            address="Downs St, Redcliffe",
            status="Standby",
            capacity="500",
            details=None,
            latitude=-27.2285,
            longitude=153.1105,
            distance_km=0.24,
        ),
        nearest_waste_facility=NearbyAmenity(
            name="Redcliffe Transfer Station",
            amenity_type="Transfer Station",
            suburb="Kippa-Ring",
            address="Duffield Rd, Kippa-Ring",
            detail="Open 7 days",
            latitude=-27.2210,
            longitude=153.0890,
            distance_km=2.51,
        ),
        nearest_dog_park=NearbyAmenity(
            name="Kroll Gardens Dog Park",
            amenity_type="Off-Leash Dog Park",
            suburb="Clontarf",
            address="Duffield Rd, Clontarf",
            detail="Fenced agility area",
            latitude=-27.2510,
            longitude=153.0820,
            distance_km=3.83,
        ),
        public_holidays=(
            HolidayEvent(
                name="Anzac Day",
                start_date=date(2026, 4, 25),
                end_date=date(2026, 4, 26),
                kind="public",
                description="Queensland public holiday",
            ),
            HolidayEvent(
                name="Labour Day",
                start_date=date(2026, 5, 4),
                end_date=date(2026, 5, 5),
                kind="public",
                description="Queensland public holiday",
            ),
        ),
        school_holidays=(
            HolidayEvent(
                name="Autumn School Holidays",
                start_date=date(2026, 4, 3),
                end_date=date(2026, 4, 19),
                kind="school",
                description="QLD State School Holidays",
            ),
            HolidayEvent(
                name="Winter School Holidays",
                start_date=date(2026, 6, 27),
                end_date=date(2026, 7, 12),
                kind="school",
                description="QLD State School Holidays",
            ),
        ),
    )


@pytest.fixture
def mock_client(
    sample_emergency_data: EmergencyData,
    sample_coast_data: CoastAndWaterData,
    sample_community_data: CommunityData,
) -> MagicMock:
    """Return a mocked MoretonBayClient returning the sample domain models."""
    client = MagicMock(spec=MoretonBayClient)
    client.fetch_nearest_rain_gauge = AsyncMock(
        return_value=sample_emergency_data.rain_gauge
    )
    client.fetch_nearest_water_gauge = AsyncMock(
        return_value=sample_emergency_data.water_gauge
    )
    client.fetch_bushfire_warnings = AsyncMock(
        return_value=list(sample_emergency_data.bushfire_warnings)
    )
    client.fetch_road_incidents = AsyncMock(
        return_value=list(sample_emergency_data.road_incidents)
    )
    client.fetch_open_disaster_facilities = AsyncMock(
        return_value=list(sample_emergency_data.open_facilities)
    )

    client.fetch_storm_tide = AsyncMock(return_value=sample_coast_data.storm_tide)
    client.fetch_wave_buoy = AsyncMock(return_value=sample_coast_data.wave_buoy)
    client.fetch_dam_levels = AsyncMock(return_value=dict(sample_coast_data.dams))

    client.fetch_waste_property = AsyncMock(return_value=sample_community_data.waste)
    client.fetch_waste_for_point = AsyncMock(return_value=sample_community_data.waste)
    client.fetch_development_applications = AsyncMock(
        return_value=list(sample_community_data.development_applications)
    )
    client.fetch_capital_projects = AsyncMock(
        return_value=list(sample_community_data.capital_projects)
    )
    client.fetch_planned_burns = AsyncMock(
        return_value=list(sample_community_data.planned_burns)
    )
    client.fetch_property_profile = AsyncMock(
        return_value=sample_community_data.property_profile
    )
    client.fetch_nearest_evac_centre = AsyncMock(
        return_value=sample_community_data.nearest_evac_centre
    )
    client.fetch_nearest_waste_facility = AsyncMock(
        return_value=sample_community_data.nearest_waste_facility
    )
    client.fetch_nearest_dog_park = AsyncMock(
        return_value=sample_community_data.nearest_dog_park
    )
    client.fetch_public_holidays = AsyncMock(
        return_value=list(sample_community_data.public_holidays)
    )
    client.fetch_school_holidays = AsyncMock(
        return_value=list(sample_community_data.school_holidays)
    )
    return client


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a MockConfigEntry configured for Redcliffe (zone.home)."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="City of Moreton Bay (Home)",
        unique_id=f"{DEFAULT_ZONE}_{SAMPLE_ADDRESS.lower()}",
        data={
            CONF_ZONE: DEFAULT_ZONE,
            CONF_RADIUS_KM: DEFAULT_RADIUS_KM,
            CONF_BUSHFIRE_RADIUS_KM: DEFAULT_BUSHFIRE_RADIUS_KM,
            CONF_ADDRESS: SAMPLE_ADDRESS,
        },
        options={},
    )
