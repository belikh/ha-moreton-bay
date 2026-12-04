"""Tests for Emergency, CoastAndWater, and Community DataUpdateCoordinators."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.moreton_bay.client import MoretonBayApiError
from custom_components.moreton_bay.const import (
    CONF_ADDRESS,
    CONF_BUSHFIRE_RADIUS_KM,
    CONF_COAST_INTERVAL_MIN,
    CONF_COMMUNITY_INTERVAL_HOURS,
    CONF_EMERGENCY_INTERVAL_MIN,
    CONF_RADIUS_KM,
    CONF_ZONE,
    DOMAIN,
)
from custom_components.moreton_bay.coordinator import (
    CoastAndWaterCoordinator,
    CommunityCoordinator,
    EmergencyCoordinator,
    get_entry_option,
    resolve_coordinates,
)
from custom_components.moreton_bay.models import (
    CoastAndWaterData,
    CommunityData,
    DamLevel,
    EmergencyData,
    RainGauge,
    StormTideReading,
    WasteProperty,
)

from .conftest import REDCLIFFE_LAT, REDCLIFFE_LON, SAMPLE_ADDRESS


class TestOptionsPrecedenceAndCoordinates:
    """Verify options always override data and coordinate resolution works."""

    def test_options_override_data(self, hass: HomeAssistant) -> None:
        hass.states.async_set(
            "zone.home",
            "0",
            {"latitude": REDCLIFFE_LAT, "longitude": REDCLIFFE_LON},
        )
        hass.states.async_set(
            "zone.caboolture",
            "0",
            {"latitude": -27.0846, "longitude": 152.9510},
        )
        entry = MockConfigEntry(
            domain=DOMAIN,
            data={
                CONF_ZONE: "zone.home",
                CONF_RADIUS_KM: 5.0,
                CONF_BUSHFIRE_RADIUS_KM: 25.0,
                CONF_ADDRESS: SAMPLE_ADDRESS,
            },
            options={
                CONF_ZONE: "zone.caboolture",
                CONF_RADIUS_KM: 12.5,
                CONF_BUSHFIRE_RADIUS_KM: 50.0,
                CONF_ADDRESS: "1 KING ST CABOOLTURE",
                CONF_EMERGENCY_INTERVAL_MIN: 15,
                CONF_COAST_INTERVAL_MIN: 45,
                CONF_COMMUNITY_INTERVAL_HOURS: 12,
            },
        )
        assert get_entry_option(entry, CONF_RADIUS_KM) == 12.5
        assert get_entry_option(entry, CONF_ADDRESS) == "1 KING ST CABOOLTURE"
        assert resolve_coordinates(hass, entry) == (-27.0846, 152.9510)

        client = MagicMock()
        em = EmergencyCoordinator(hass, entry, client)
        coast = CoastAndWaterCoordinator(hass, entry, client)
        comm = CommunityCoordinator(hass, entry, client)

        assert em.radius_km == 12.5
        assert em.bushfire_radius_km == 50.0
        assert em.update_interval == timedelta(minutes=15)
        assert coast.update_interval == timedelta(minutes=45)
        assert comm.radius_km == 12.5
        assert comm.address == "1 KING ST CABOOLTURE"
        assert comm.update_interval == timedelta(hours=12)


class TestEmergencyCoordinator:
    """Tests for EmergencyCoordinator refresh, partial failure, and total failure."""

    async def test_full_refresh_populates_all_fields(
        self,
        hass: HomeAssistant,
        setup_home_zone: None,
        mock_config_entry: MockConfigEntry,
        mock_client: MagicMock,
        sample_emergency_data: EmergencyData,
    ) -> None:
        mock_config_entry.add_to_hass(hass)
        coord = EmergencyCoordinator(hass, mock_config_entry, mock_client)
        data = await coord._async_update_data()

        assert data == sample_emergency_data
        mock_client.fetch_nearest_rain_gauge.assert_awaited_once_with(
            REDCLIFFE_LAT, REDCLIFFE_LON
        )
        mock_client.fetch_bushfire_warnings.assert_awaited_once_with(
            REDCLIFFE_LAT, REDCLIFFE_LON, 25.0
        )
        mock_client.fetch_road_incidents.assert_awaited_once_with(
            REDCLIFFE_LAT, REDCLIFFE_LON, 5.0
        )

    async def test_partial_failure_preserves_previous_values(
        self,
        hass: HomeAssistant,
        setup_home_zone: None,
        mock_config_entry: MockConfigEntry,
        mock_client: MagicMock,
        sample_emergency_data: EmergencyData,
    ) -> None:
        mock_config_entry.add_to_hass(hass)
        coord = EmergencyCoordinator(hass, mock_config_entry, mock_client)
        coord.data = sample_emergency_data

        new_rain = RainGauge(
            site_name="Redcliffe Alert",
            site_code="540123",
            suburb="Redcliffe",
            latitude=-27.2301,
            longitude=153.1130,
            distance_km=0.07,
            rainfall_1h=9.9,
            rainfall_24h=45.0,
        )
        mock_client.fetch_nearest_rain_gauge = AsyncMock(return_value=new_rain)
        mock_client.fetch_nearest_water_gauge = AsyncMock(
            side_effect=MoretonBayApiError("water gauge timeout")
        )
        mock_client.fetch_bushfire_warnings = AsyncMock(
            side_effect=MoretonBayApiError("qfd 503")
        )
        mock_client.fetch_road_incidents = AsyncMock(return_value=[])
        mock_client.fetch_open_disaster_facilities = AsyncMock(
            side_effect=MoretonBayApiError("facilities down")
        )

        updated = await coord._async_update_data()
        # Succeeded sources updated:
        assert updated.rain_gauge == new_rain
        assert updated.road_incidents == ()
        # Failed sources kept previous data (never wiped!):
        assert updated.water_gauge == sample_emergency_data.water_gauge
        assert updated.bushfire_warnings == sample_emergency_data.bushfire_warnings
        assert updated.open_facilities == sample_emergency_data.open_facilities

    async def test_total_failure_raises_update_failed(
        self,
        hass: HomeAssistant,
        setup_home_zone: None,
        mock_config_entry: MockConfigEntry,
        mock_client: MagicMock,
    ) -> None:
        mock_config_entry.add_to_hass(hass)
        err = MoretonBayApiError("network down")
        mock_client.fetch_nearest_rain_gauge = AsyncMock(side_effect=err)
        mock_client.fetch_nearest_water_gauge = AsyncMock(side_effect=err)
        mock_client.fetch_bushfire_warnings = AsyncMock(side_effect=err)
        mock_client.fetch_road_incidents = AsyncMock(side_effect=err)
        mock_client.fetch_open_disaster_facilities = AsyncMock(side_effect=err)

        coord = EmergencyCoordinator(hass, mock_config_entry, mock_client)
        with pytest.raises(UpdateFailed, match="emergency"):
            await coord._async_update_data()


class TestCoastAndWaterCoordinator:
    """Tests for CoastAndWaterCoordinator including 6-hour dam refresh throttling."""

    async def test_full_refresh_and_6h_dam_throttle(
        self,
        hass: HomeAssistant,
        setup_home_zone: None,
        mock_config_entry: MockConfigEntry,
        mock_client: MagicMock,
        sample_coast_data: CoastAndWaterData,
    ) -> None:
        mock_config_entry.add_to_hass(hass)
        coord = CoastAndWaterCoordinator(hass, mock_config_entry, mock_client)

        # First refresh fetches storm tide, wave buoy, and dams.
        first = await coord._async_update_data()
        coord.data = first
        assert first == sample_coast_data
        assert mock_client.fetch_dam_levels.await_count == 1

        # Second refresh immediately skips dams (throttled to 6h) and preserves them.
        new_tide = StormTideReading(
            site="Scarborough",
            datetime_str="2026-04-14 12:30:00",
            water_level=1.75,
            prediction=1.60,
            residual=0.15,
            latitude=-27.1975,
            longitude=153.1078,
            distance_km=3.61,
        )
        mock_client.fetch_storm_tide = AsyncMock(return_value=new_tide)
        second = await coord._async_update_data()
        coord.data = second
        assert second.storm_tide == new_tide
        assert second.dams == sample_coast_data.dams
        assert mock_client.fetch_dam_levels.await_count == 1

        # Simulate >6 hours elapsed -> dams refresh again!
        coord._last_dams_fetch = datetime.now(tz=UTC) - timedelta(hours=6, minutes=1)
        updated_dams = {
            **sample_coast_data.dams,
            "north_pine": DamLevel(
                key="north_pine",
                name="North Pine Dam",
                percentage=88.0,
                source_id="101",
            ),
        }
        mock_client.fetch_dam_levels = AsyncMock(return_value=updated_dams)
        third = await coord._async_update_data()
        assert third.dams["north_pine"].percentage == 88.0
        assert mock_client.fetch_dam_levels.await_count == 1

    async def test_partial_failure_preserves_previous_values(
        self,
        hass: HomeAssistant,
        setup_home_zone: None,
        mock_config_entry: MockConfigEntry,
        mock_client: MagicMock,
        sample_coast_data: CoastAndWaterData,
    ) -> None:
        mock_config_entry.add_to_hass(hass)
        coord = CoastAndWaterCoordinator(hass, mock_config_entry, mock_client)
        coord.data = sample_coast_data
        coord._last_dams_fetch = datetime.now(tz=UTC) - timedelta(hours=7)

        mock_client.fetch_storm_tide = AsyncMock(
            side_effect=MoretonBayApiError("tide down")
        )
        mock_client.fetch_dam_levels = AsyncMock(
            side_effect=MoretonBayApiError("seqwater down")
        )

        updated = await coord._async_update_data()
        assert updated.storm_tide == sample_coast_data.storm_tide
        assert updated.wave_buoy == sample_coast_data.wave_buoy
        assert updated.dams == sample_coast_data.dams

    async def test_total_failure_raises_update_failed(
        self,
        hass: HomeAssistant,
        setup_home_zone: None,
        mock_config_entry: MockConfigEntry,
        mock_client: MagicMock,
    ) -> None:
        mock_config_entry.add_to_hass(hass)
        err = MoretonBayApiError("all coast down")
        mock_client.fetch_storm_tide = AsyncMock(side_effect=err)
        mock_client.fetch_wave_buoy = AsyncMock(side_effect=err)
        mock_client.fetch_dam_levels = AsyncMock(side_effect=err)

        coord = CoastAndWaterCoordinator(hass, mock_config_entry, mock_client)
        with pytest.raises(UpdateFailed, match="coastal"):
            await coord._async_update_data()


class TestCommunityCoordinator:
    """Tests for CommunityCoordinator refresh, fallback, partial and total failures."""

    async def test_full_refresh_and_waste_point_fallback(
        self,
        hass: HomeAssistant,
        setup_home_zone: None,
        mock_config_entry: MockConfigEntry,
        mock_client: MagicMock,
        sample_community_data: CommunityData,
    ) -> None:
        mock_config_entry.add_to_hass(hass)
        # If exact address lookup returns None, falls back to spatial point lookup.
        fallback_waste = WasteProperty(
            address="12 ANZAC AVENUE REDCLIFFE",
            bin_day="TUESDAY",
            recycle_week="WEEK 1",
        )
        mock_client.fetch_waste_property = AsyncMock(return_value=None)
        mock_client.fetch_waste_for_point = AsyncMock(return_value=fallback_waste)

        coord = CommunityCoordinator(hass, mock_config_entry, mock_client)
        data = await coord._async_update_data()

        assert data.waste == fallback_waste
        assert data.property_profile == sample_community_data.property_profile
        assert data.public_holidays == sample_community_data.public_holidays
        assert data.school_holidays == sample_community_data.school_holidays
        mock_client.fetch_waste_property.assert_awaited_once_with(SAMPLE_ADDRESS)
        mock_client.fetch_waste_for_point.assert_awaited_once_with(
            REDCLIFFE_LAT, REDCLIFFE_LON
        )

    async def test_partial_failure_preserves_previous_values(
        self,
        hass: HomeAssistant,
        setup_home_zone: None,
        mock_config_entry: MockConfigEntry,
        mock_client: MagicMock,
        sample_community_data: CommunityData,
    ) -> None:
        mock_config_entry.add_to_hass(hass)
        coord = CommunityCoordinator(hass, mock_config_entry, mock_client)
        coord.data = sample_community_data

        err = MoretonBayApiError("source timeout")
        mock_client.fetch_waste_property = AsyncMock(side_effect=err)
        mock_client.fetch_property_profile = AsyncMock(side_effect=err)
        mock_client.fetch_public_holidays = AsyncMock(side_effect=err)
        mock_client.fetch_school_holidays = AsyncMock(side_effect=err)
        mock_client.fetch_development_applications = AsyncMock(return_value=[])

        updated = await coord._async_update_data()
        assert updated.waste == sample_community_data.waste
        assert updated.property_profile == sample_community_data.property_profile
        assert updated.public_holidays == sample_community_data.public_holidays
        assert updated.school_holidays == sample_community_data.school_holidays
        assert updated.development_applications == ()

    async def test_total_failure_raises_update_failed(
        self,
        hass: HomeAssistant,
        setup_home_zone: None,
        mock_config_entry: MockConfigEntry,
        mock_client: MagicMock,
    ) -> None:
        mock_config_entry.add_to_hass(hass)
        err = MoretonBayApiError("all community sources down")
        mock_client.fetch_waste_property = AsyncMock(side_effect=err)
        mock_client.fetch_waste_for_point = AsyncMock(side_effect=err)
        mock_client.fetch_development_applications = AsyncMock(side_effect=err)
        mock_client.fetch_capital_projects = AsyncMock(side_effect=err)
        mock_client.fetch_planned_burns = AsyncMock(side_effect=err)
        mock_client.fetch_property_profile = AsyncMock(side_effect=err)
        mock_client.fetch_nearest_evac_centre = AsyncMock(side_effect=err)
        mock_client.fetch_nearest_waste_facility = AsyncMock(side_effect=err)
        mock_client.fetch_nearest_dog_park = AsyncMock(side_effect=err)
        mock_client.fetch_public_holidays = AsyncMock(side_effect=err)
        mock_client.fetch_school_holidays = AsyncMock(side_effect=err)

        coord = CommunityCoordinator(hass, mock_config_entry, mock_client)
        with pytest.raises(UpdateFailed, match="community"):
            await coord._async_update_data()
