"""Integration lifecycle tests for all platforms and diagnostics."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

from homeassistant.components.calendar import DOMAIN as CALENDAR_DOMAIN
from homeassistant.components.calendar import CalendarEntity
from homeassistant.components.diagnostics import REDACTED
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_UNIT_OF_MEASUREMENT,
    PERCENTAGE,
    STATE_OFF,
    STATE_ON,
    STATE_UNKNOWN,
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.moreton_bay.binary_sensor import (
    COMMUNITY_BINARY_SENSORS,
    EMERGENCY_BINARY_SENSORS,
)
from custom_components.moreton_bay.const import DOMAIN
from custom_components.moreton_bay.diagnostics import async_get_config_entry_diagnostics
from custom_components.moreton_bay.models import (
    BushfireWarning,
    CoastAndWaterData,
    CommunityData,
    EmergencyData,
    HolidayEvent,
    RoadIncident,
)
from custom_components.moreton_bay.sensor import (
    COAST_SENSORS,
    COMMUNITY_SENSORS,
    EMERGENCY_SENSORS,
)

_INIT_CLIENT_PATCH = "custom_components.moreton_bay.MoretonBayClient"
# Monday 2026-04-13 is 14 weeks after EPOCH (2026-01-05) -> WEEK 1,
# night before Tuesday 2026-04-14 bin day, and inside Autumn School Holidays.
_FROZEN_MONDAY = datetime(2026, 4, 13, 18, 0, tzinfo=UTC)


def _entity_id(
    ent_reg: er.EntityRegistry,
    platform: str,
    entry_id: str,
    suffix: str,
) -> str:
    """Resolve entity_id by unique_id suffix and assert it exists."""
    eid = ent_reg.async_get_entity_id(platform, DOMAIN, f"{entry_id}_{suffix}")
    assert eid is not None, f"Missing entity for {platform} suffix={suffix}"
    return eid


async def _setup_integration(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    mock_client: MagicMock,
) -> None:
    """Add config entry and run full async_setup_entry with mocked client."""
    entry.add_to_hass(hass)
    with patch(_INIT_CLIENT_PATCH, return_value=mock_client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


async def test_setup_unload_and_all_27_sensors(
    hass: HomeAssistant,
    setup_home_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: MagicMock,
    freezer: MagicMock,
) -> None:
    """Verify setup/unload lifecycle and all 27 sensors (populated & empty)."""
    freezer.move_to(_FROZEN_MONDAY)
    await _setup_integration(hass, mock_config_entry, mock_client)
    assert mock_config_entry.state is ConfigEntryState.LOADED

    ent_reg = er.async_get(hass)
    all_sensor_keys = [
        *[desc.key for desc in EMERGENCY_SENSORS],
        *[desc.key for desc in COAST_SENSORS],
        *[desc.key for desc in COMMUNITY_SENSORS],
    ]
    assert len(all_sensor_keys) == 27

    expected_states: dict[str, tuple[str, str | None, str | None]] = {
        # key: (state, device_class, unit)
        "bushfire_warnings": ("2", None, None),
        "road_closures": ("1", None, None),
        "open_disaster_facilities": ("1", None, None),
        "nearest_rainfall_1h": (
            "4.2",
            "precipitation",
            UnitOfPrecipitationDepth.MILLIMETERS,
        ),
        "nearest_rainfall_24h": (
            "35.8",
            "precipitation",
            UnitOfPrecipitationDepth.MILLIMETERS,
        ),
        "nearest_water_level": ("2.15", "distance", UnitOfLength.METERS),
        "storm_tide_level": ("1.62", "distance", UnitOfLength.METERS),
        "storm_tide_residual": ("0.14", "distance", UnitOfLength.METERS),
        "wave_height": ("0.85", "distance", UnitOfLength.METERS),
        "sea_temperature": ("24.3", "temperature", UnitOfTemperature.CELSIUS),
        "dam_north_pine": ("86.4", None, PERCENTAGE),
        "dam_sideling_creek": ("92.1", None, PERCENTAGE),
        "dam_wivenhoe": ("74.8", None, PERCENTAGE),
        "dam_somerset": ("81.2", None, PERCENTAGE),
        "next_bin_collection": ("2026-04-14", "date", None),
        "next_recycling_collection": ("2026-04-14", "date", None),
        "next_organics_collection": ("2026-04-21", "date", None),
        "bin_day": ("Tuesday", None, None),
        "this_week_bins": ("General Waste & Recycling", None, None),
        "nearest_evac_centre": ("Redcliffe Cultural Centre", None, None),
        "development_applications": ("1", None, None),
        "capital_projects": ("1", None, None),
        "planned_burns": ("1", None, None),
        "nearest_waste_facility": ("Redcliffe Transfer Station", None, None),
        "nearest_dog_park": ("Kroll Gardens Dog Park", None, None),
        "council_division": ("Division 6", None, None),
        "planning_zone": ("General Residential", None, None),
    }
    assert set(expected_states.keys()) == set(all_sensor_keys)

    for key, (exp_state, exp_dc, exp_unit) in expected_states.items():
        eid = _entity_id(ent_reg, "sensor", mock_config_entry.entry_id, key)
        state = hass.states.get(eid)
        assert state is not None, f"Missing state for {key}"
        assert state.state == exp_state, f"Sensor {key}: got {state.state}"
        assert state.attributes.get(ATTR_DEVICE_CLASS) == exp_dc
        assert state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) == exp_unit

    # Spot-check key attributes across domains
    bf_state = hass.states.get(
        _entity_id(ent_reg, "sensor", mock_config_entry.entry_id, "bushfire_warnings")
    )
    assert bf_state is not None
    assert bf_state.attributes["highest_level"] == "Watch and Act"
    assert bf_state.attributes["nearest_km"] == 15.4
    assert len(bf_state.attributes["warnings"]) == 2

    rain_state = hass.states.get(
        _entity_id(ent_reg, "sensor", mock_config_entry.entry_id, "nearest_rainfall_1h")
    )
    assert rain_state is not None
    assert rain_state.attributes["site_name"] == "Redcliffe Alert"
    assert rain_state.attributes["rainfall_3h"] == 10.5

    div_state = hass.states.get(
        _entity_id(ent_reg, "sensor", mock_config_entry.entry_id, "council_division")
    )
    assert div_state is not None
    assert div_state.attributes["postcode"] == "4020"
    assert div_state.attributes["storm_tide_hazard"] == "Medium"

    # Push empty data to verify None/unknown handling across all 27 sensors
    runtime = mock_config_entry.runtime_data
    runtime.emergency.async_set_updated_data(EmergencyData())
    runtime.coast.async_set_updated_data(CoastAndWaterData())
    runtime.community.async_set_updated_data(CommunityData())
    await hass.async_block_till_done()

    zero_count_keys = {
        "bushfire_warnings",
        "road_closures",
        "open_disaster_facilities",
        "development_applications",
        "capital_projects",
        "planned_burns",
    }
    for key in all_sensor_keys:
        eid = _entity_id(ent_reg, "sensor", mock_config_entry.entry_id, key)
        state = hass.states.get(eid)
        assert state is not None
        if key in zero_count_keys:
            assert state.state == "0"
        else:
            assert state.state == STATE_UNKNOWN, f"{key} should be unknown when empty"

    # Unload cleanly
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


async def test_all_9_binary_sensors_on_and_off(
    hass: HomeAssistant,
    setup_home_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: MagicMock,
    sample_community_data: CommunityData,
    freezer: MagicMock,
) -> None:
    """Verify all 9 binary sensors report both ON and OFF states accurately."""
    freezer.move_to(_FROZEN_MONDAY)
    await _setup_integration(hass, mock_config_entry, mock_client)

    ent_reg = er.async_get(hass)
    all_bs_keys = [
        *[desc.key for desc in EMERGENCY_BINARY_SENSORS],
        *[desc.key for desc in COMMUNITY_BINARY_SENSORS],
    ]
    assert len(all_bs_keys) == 9

    # Initial state on Monday 2026-04-13 (WEEK 1, Autumn School Holidays)
    initial_expected = {
        "bushfire_warning_nearby": STATE_ON,
        "flooded_roads_nearby": STATE_ON,
        "disaster_facilities_open": STATE_ON,
        "local_flood_alert": STATE_ON,
        "put_bins_out_tonight": STATE_ON,
        "recycling_out_tonight": STATE_ON,
        "organics_out_tonight": STATE_OFF,
        "qld_public_holiday": STATE_OFF,
        "qld_school_holidays": STATE_ON,
    }
    for key, exp in initial_expected.items():
        eid = _entity_id(ent_reg, "binary_sensor", mock_config_entry.entry_id, key)
        state = hass.states.get(eid)
        assert state is not None
        assert state.state == exp, f"{key}: expected {exp}, got {state.state}"

    # Flip conditions: clear emergencies, switch waste to WEEK 2 (organics tonight),
    # add a public holiday today, remove school holidays.
    runtime = mock_config_entry.runtime_data
    runtime.emergency.async_set_updated_data(EmergencyData())
    assert sample_community_data.waste is not None
    runtime.community.async_set_updated_data(
        replace(
            sample_community_data,
            waste=replace(sample_community_data.waste, recycle_week="WEEK 2"),
            public_holidays=(
                HolidayEvent(
                    name="Test QLD Holiday",
                    start_date=date(2026, 4, 13),
                    end_date=date(2026, 4, 14),
                    kind="public",
                ),
            ),
            school_holidays=(),
        )
    )
    await hass.async_block_till_done()

    flipped_expected = {
        "bushfire_warning_nearby": STATE_OFF,
        "flooded_roads_nearby": STATE_OFF,
        "disaster_facilities_open": STATE_OFF,
        "local_flood_alert": STATE_OFF,
        "put_bins_out_tonight": STATE_ON,
        "recycling_out_tonight": STATE_OFF,
        "organics_out_tonight": STATE_ON,
        "qld_public_holiday": STATE_ON,
        "qld_school_holidays": STATE_OFF,
    }
    for key, exp in flipped_expected.items():
        eid = _entity_id(ent_reg, "binary_sensor", mock_config_entry.entry_id, key)
        state = hass.states.get(eid)
        assert state is not None
        assert state.state == exp, f"Flipped {key}: expected {exp}, got {state.state}"

    # Also verify put_bins_out_tonight turns OFF when waste is None
    runtime.community.async_set_updated_data(CommunityData())
    await hass.async_block_till_done()
    bins_eid = _entity_id(
        ent_reg, "binary_sensor", mock_config_entry.entry_id, "put_bins_out_tonight"
    )
    bins_state = hass.states.get(bins_eid)
    assert bins_state is not None
    assert bins_state.state == STATE_OFF


async def test_calendars_event_and_async_get_events(
    hass: HomeAssistant,
    setup_home_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: MagicMock,
    freezer: MagicMock,
) -> None:
    """Verify waste_calendar and holidays_calendar .event and async_get_events."""
    freezer.move_to(_FROZEN_MONDAY)
    await _setup_integration(hass, mock_config_entry, mock_client)

    ent_reg = er.async_get(hass)
    waste_eid = _entity_id(
        ent_reg, "calendar", mock_config_entry.entry_id, "waste_calendar"
    )
    holidays_eid = _entity_id(
        ent_reg, "calendar", mock_config_entry.entry_id, "holidays_calendar"
    )

    cal_component = hass.data[CALENDAR_DOMAIN]
    waste_entity = cal_component.get_entity(waste_eid)
    holidays_entity = cal_component.get_entity(holidays_eid)
    assert isinstance(waste_entity, CalendarEntity)
    assert isinstance(holidays_entity, CalendarEntity)

    # Waste calendar: next event is Tuesday 2026-04-14 (General Waste & Recycling)
    next_waste = waste_entity.event
    assert next_waste is not None
    assert next_waste.start == date(2026, 4, 14)
    assert next_waste.end == date(2026, 4, 15)
    assert next_waste.summary == "General Waste & Recycling"

    waste_range = await waste_entity.async_get_events(
        hass,
        datetime(2026, 4, 13, 0, 0, tzinfo=UTC),
        datetime(2026, 4, 28, 23, 59, tzinfo=UTC),
    )
    assert [ev.start for ev in waste_range] == [
        date(2026, 4, 14),
        date(2026, 4, 21),
        date(2026, 4, 28),
    ]
    assert waste_range[1].summary == "General Waste & Garden Organics"

    # Holidays calendar: currently active Autumn School Holidays
    current_holiday = holidays_entity.event
    assert current_holiday is not None
    assert current_holiday.summary == "Autumn School Holidays"
    assert current_holiday.start == date(2026, 4, 3)

    holiday_range = await holidays_entity.async_get_events(
        hass,
        datetime(2026, 4, 1, 0, 0, tzinfo=UTC),
        datetime(2026, 5, 10, 0, 0, tzinfo=UTC),
    )
    assert [ev.summary for ev in holiday_range] == [
        "Autumn School Holidays",
        "Anzac Day",
        "Labour Day",
    ]


async def test_dynamic_geo_location_add_update_and_remove(
    hass: HomeAssistant,
    setup_home_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: MagicMock,
) -> None:
    """Verify bushfire & road geo_location entities add, update, and remove."""
    await _setup_integration(hass, mock_config_entry, mock_client)

    ent_reg = er.async_get(hass)
    fire1_eid = _entity_id(
        ent_reg, "geo_location", mock_config_entry.entry_id, "geo_bushfire_qfd-001"
    )
    fire2_eid = _entity_id(
        ent_reg, "geo_location", mock_config_entry.entry_id, "geo_bushfire_qfd-002"
    )
    road1_eid = _entity_id(
        ent_reg, "geo_location", mock_config_entry.entry_id, "geo_road_council_road-101"
    )

    fire1_state = hass.states.get(fire1_eid)
    assert fire1_state is not None
    assert fire1_state.state == "15.4"
    assert fire1_state.attributes["level"] == "Advice"

    road1_state = hass.states.get(road1_eid)
    assert road1_state is not None
    assert road1_state.attributes["road"] == "Anzac Avenue"

    # Update qfd-001 in place, clear qfd-002 & road-101, add road-202
    runtime = mock_config_entry.runtime_data
    runtime.emergency.async_set_updated_data(
        EmergencyData(
            bushfire_warnings=(
                BushfireWarning(
                    unique_id="qfd-001",
                    title="Emergency Warning - Narangba",
                    level="Emergency Warning",
                    call_to_action="Leave immediately",
                    text="Escalated fire.",
                    latitude=-27.2010,
                    longitude=152.9610,
                    distance_km=14.9,
                ),
            ),
            road_incidents=(
                RoadIncident(
                    incident_id="road-202",
                    source="qldtraffic",
                    title="Bruce Hwy Crash",
                    road="Bruce Highway",
                    suburb="North Lakes",
                    status="Active",
                    reason="Crash",
                    event_type="Crash",
                    impact_type="Lanes Blocked",
                    delay="30 mins",
                    description="Multi-vehicle crash",
                    advice="Expect delays",
                    latitude=-27.2350,
                    longitude=153.0150,
                    distance_km=9.7,
                ),
            ),
        )
    )
    await hass.async_block_till_done()

    # qfd-001 updated in place (same entity_id)
    updated_fire1 = hass.states.get(fire1_eid)
    assert updated_fire1 is not None
    assert updated_fire1.state == "14.9"
    assert updated_fire1.attributes["level"] == "Emergency Warning"
    assert updated_fire1.attributes["title"] == "Emergency Warning - Narangba"

    # qfd-002 and road-101 removed cleanly from state machine & entity registry
    assert hass.states.get(fire2_eid) is None
    assert ent_reg.async_get(fire2_eid) is None
    assert hass.states.get(road1_eid) is None
    assert ent_reg.async_get(road1_eid) is None

    # road-202 added
    road2_eid = _entity_id(
        ent_reg,
        "geo_location",
        mock_config_entry.entry_id,
        "geo_road_qldtraffic_road-202",
    )
    road2_state = hass.states.get(road2_eid)
    assert road2_state is not None
    assert road2_state.state == "9.7"
    assert road2_state.attributes["road"] == "Bruce Highway"


async def test_diagnostics_redacts_sensitive_fields(
    hass: HomeAssistant,
    setup_home_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: MagicMock,
) -> None:
    """Verify diagnostics redacts address, latitude, longitude, and lot_plan."""
    await _setup_integration(hass, mock_config_entry, mock_client)

    diag = await async_get_config_entry_diagnostics(hass, mock_config_entry)

    assert diag["entry"]["data"]["address"] == REDACTED
    assert diag["entry"]["title"] == "City of Moreton Bay (Home)"

    comm_data = diag["coordinators"]["community"]["data"]
    assert comm_data["waste"]["address"] == REDACTED
    assert comm_data["waste"]["lot_plan"] == REDACTED
    assert comm_data["waste"]["bin_day"] == "TUESDAY"
    assert comm_data["property_profile"]["lot_plan"] == REDACTED
    assert comm_data["property_profile"]["division"] == "Division 6"

    em_data = diag["coordinators"]["emergency"]["data"]
    assert em_data["rain_gauge"]["latitude"] == REDACTED
    assert em_data["rain_gauge"]["longitude"] == REDACTED
    assert em_data["rain_gauge"]["site_name"] == "Redcliffe Alert"
    assert em_data["open_facilities"][0]["address"] == REDACTED

    coast_data = diag["coordinators"]["coast"]["data"]
    assert coast_data["storm_tide"]["latitude"] == REDACTED
    assert coast_data["storm_tide"]["longitude"] == REDACTED
    assert coast_data["dams"]["north_pine"]["percentage"] == 86.4
