"""Tiered DataUpdateCoordinators for City of Moreton Bay."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import MoretonBayClient
from .const import (
    CONF_ADDRESS,
    CONF_BUSHFIRE_RADIUS_KM,
    CONF_COAST_INTERVAL_MIN,
    CONF_COMMUNITY_INTERVAL_HOURS,
    CONF_EMERGENCY_INTERVAL_MIN,
    CONF_RADIUS_KM,
    CONF_SCAN_INTERVAL,
    CONF_ZONE,
    DEFAULT_BUSHFIRE_RADIUS_KM,
    DEFAULT_COAST_INTERVAL,
    DEFAULT_COMMUNITY_INTERVAL,
    DEFAULT_DAM_REFRESH_INTERVAL,
    DEFAULT_EMERGENCY_INTERVAL,
    DEFAULT_RADIUS_KM,
    DEFAULT_ZONE,
    DOMAIN,
)
from .models import (
    CoastAndWaterData,
    CommunityData,
    EmergencyData,
    WasteProperty,
)

_LOGGER = logging.getLogger(__name__)


def get_entry_option(entry: ConfigEntry, key: str, default: Any = None) -> Any:
    """Return a config setting where options always override data."""
    if key in entry.options and entry.options[key] is not None:
        return entry.options[key]
    if key in entry.data and entry.data[key] is not None:
        return entry.data[key]
    return default


def resolve_coordinates(
    hass: HomeAssistant, entry: ConfigEntry
) -> tuple[float, float]:
    """Resolve ``(latitude, longitude)`` from the configured zone or HA home config.

    Always reads ``entry.options`` before ``entry.data``.
    """
    zone_entity = str(get_entry_option(entry, CONF_ZONE, DEFAULT_ZONE) or DEFAULT_ZONE)
    zone_state = hass.states.get(zone_entity)
    if zone_state is not None:
        raw_lat = zone_state.attributes.get("latitude")
        raw_lon = zone_state.attributes.get("longitude")
        if raw_lat is not None and raw_lon is not None:
            try:
                return (float(raw_lat), float(raw_lon))
            except (TypeError, ValueError):
                _LOGGER.debug(
                    "Invalid coordinates on %s; falling back to HA home coordinates",
                    zone_entity,
                )
    return (float(hass.config.latitude), float(hass.config.longitude))


def _float_option(entry: ConfigEntry, key: str, default: float) -> float:
    """Parse a positive float setting from options/data."""
    raw = get_entry_option(entry, key, default)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


class EmergencyCoordinator(DataUpdateCoordinator[EmergencyData]):
    """Fast-cadence coordinator for rainfall, flood, bushfire, road & disaster data."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: MoretonBayClient,
    ) -> None:
        """Initialise the emergency telemetry coordinator."""
        interval_min = _float_option(
            entry,
            CONF_EMERGENCY_INTERVAL_MIN,
            DEFAULT_EMERGENCY_INTERVAL.total_seconds() / 60.0,
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_emergency",
            update_interval=timedelta(minutes=interval_min),
        )
        self.client = client

    @property
    def radius_km(self) -> float:
        """Return configured local proximity radius in kilometres."""
        return _float_option(self.config_entry, CONF_RADIUS_KM, DEFAULT_RADIUS_KM)

    @property
    def bushfire_radius_km(self) -> float:
        """Return configured bushfire warning radius in kilometres."""
        return _float_option(
            self.config_entry, CONF_BUSHFIRE_RADIUS_KM, DEFAULT_BUSHFIRE_RADIUS_KM
        )

    async def _async_update_data(self) -> EmergencyData:
        """Fetch live emergency telemetry with partial-failure resilience."""
        lat, lon = resolve_coordinates(self.hass, self.config_entry)
        prev = self.data or EmergencyData()

        results = await asyncio.gather(
            self.client.fetch_nearest_rain_gauge(lat, lon),
            self.client.fetch_nearest_water_gauge(lat, lon),
            self.client.fetch_bushfire_warnings(lat, lon, self.bushfire_radius_km),
            self.client.fetch_road_incidents(lat, lon, self.radius_km),
            self.client.fetch_open_disaster_facilities(lat, lon),
            return_exceptions=True,
        )

        labels = (
            "rain_gauge",
            "water_gauge",
            "bushfire_warnings",
            "road_incidents",
            "open_facilities",
        )
        failures = 0
        for label, res in zip(labels, results, strict=True):
            if isinstance(res, BaseException):
                failures += 1
                _LOGGER.warning(
                    "Moreton Bay emergency source %s failed: %s", label, res
                )

        if failures == len(results):
            raise UpdateFailed("All Moreton Bay emergency data sources failed")

        rain_res, water_res, fire_res, road_res, fac_res = results
        return EmergencyData(
            rain_gauge=(
                prev.rain_gauge if isinstance(rain_res, BaseException) else rain_res
            ),
            water_gauge=(
                prev.water_gauge if isinstance(water_res, BaseException) else water_res
            ),
            bushfire_warnings=(
                prev.bushfire_warnings
                if isinstance(fire_res, BaseException)
                else tuple(fire_res)
            ),
            road_incidents=(
                prev.road_incidents
                if isinstance(road_res, BaseException)
                else tuple(road_res)
            ),
            open_facilities=(
                prev.open_facilities
                if isinstance(fac_res, BaseException)
                else tuple(fac_res)
            ),
        )


class CoastAndWaterCoordinator(DataUpdateCoordinator[CoastAndWaterData]):
    """Medium-cadence coordinator for storm tides, wave buoys, and Seqwater dams."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: MoretonBayClient,
    ) -> None:
        """Initialise the coastal and dam-level coordinator."""
        interval_min = _float_option(
            entry,
            CONF_COAST_INTERVAL_MIN,
            DEFAULT_COAST_INTERVAL.total_seconds() / 60.0,
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_coast",
            update_interval=timedelta(minutes=interval_min),
        )
        self.client = client
        self._last_dams_fetch: datetime | None = None

    def _should_refresh_dams(self, prev: CoastAndWaterData) -> bool:
        """Return True if Seqwater dam levels are due for a refresh (every 6 h)."""
        if self._last_dams_fetch is None or not prev.dams:
            return True
        return (datetime.now(tz=UTC) - self._last_dams_fetch) >= (
            DEFAULT_DAM_REFRESH_INTERVAL
        )

    async def _async_update_data(self) -> CoastAndWaterData:
        """Fetch coastal tide/wave feeds and throttled Seqwater dam levels."""
        lat, lon = resolve_coordinates(self.hass, self.config_entry)
        prev = self.data or CoastAndWaterData()
        refresh_dams = self._should_refresh_dams(prev)

        coros: list[Any] = [
            self.client.fetch_storm_tide(lat, lon),
            self.client.fetch_wave_buoy(lat, lon),
        ]
        labels = ["storm_tide", "wave_buoy"]
        if refresh_dams:
            coros.append(self.client.fetch_dam_levels())
            labels.append("dams")

        results = await asyncio.gather(*coros, return_exceptions=True)
        failures = 0
        for label, res in zip(labels, results, strict=True):
            if isinstance(res, BaseException):
                failures += 1
                _LOGGER.warning("Moreton Bay coast source %s failed: %s", label, res)

        if failures == len(results):
            raise UpdateFailed("All Moreton Bay coastal and water sources failed")

        tide_res = results[0]
        wave_res = results[1]
        dams = prev.dams
        if refresh_dams:
            dam_res = results[2]
            if not isinstance(dam_res, BaseException):
                dams = dam_res
                self._last_dams_fetch = datetime.now(tz=UTC)

        return CoastAndWaterData(
            storm_tide=(
                prev.storm_tide if isinstance(tide_res, BaseException) else tide_res
            ),
            wave_buoy=(
                prev.wave_buoy if isinstance(wave_res, BaseException) else wave_res
            ),
            dams=dams,
        )


class CommunityCoordinator(DataUpdateCoordinator[CommunityData]):
    """Slow-cadence coordinator for waste, DAs, projects, property, and holidays."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: MoretonBayClient,
    ) -> None:
        """Initialise the community and property coordinator."""
        default_hours = DEFAULT_COMMUNITY_INTERVAL.total_seconds() / 3600.0
        if CONF_COMMUNITY_INTERVAL_HOURS in entry.options or (
            CONF_COMMUNITY_INTERVAL_HOURS in entry.data
        ):
            interval_hours = _float_option(
                entry, CONF_COMMUNITY_INTERVAL_HOURS, default_hours
            )
        else:
            interval_hours = _float_option(entry, CONF_SCAN_INTERVAL, default_hours)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_community",
            update_interval=timedelta(hours=interval_hours),
        )
        self.client = client

    @property
    def radius_km(self) -> float:
        """Return configured local proximity radius in kilometres."""
        return _float_option(self.config_entry, CONF_RADIUS_KM, DEFAULT_RADIUS_KM)

    @property
    def address(self) -> str | None:
        """Return configured waste address override, if any."""
        raw = get_entry_option(self.config_entry, CONF_ADDRESS)
        text = str(raw).strip() if raw else ""
        return text or None

    async def _fetch_waste(self, lat: float, lon: float) -> WasteProperty | None:
        """Resolve waste property by configured address or spatial point fallback."""
        if self.address:
            prop = await self.client.fetch_waste_property(self.address)
            if prop is not None:
                return prop
        return await self.client.fetch_waste_for_point(lat, lon)

    async def _async_update_data(self) -> CommunityData:
        """Fetch waste, community, property profile, amenities, and holidays."""
        lat, lon = resolve_coordinates(self.hass, self.config_entry)
        prev = self.data or CommunityData()
        radius = self.radius_km

        batch_a, batch_b = await asyncio.gather(
            asyncio.gather(
                self._fetch_waste(lat, lon),
                self.client.fetch_development_applications(lat, lon, radius),
                self.client.fetch_capital_projects(lat, lon, radius),
                self.client.fetch_planned_burns(lat, lon, radius),
                self.client.fetch_property_profile(lat, lon),
                return_exceptions=True,
            ),
            asyncio.gather(
                self.client.fetch_nearest_evac_centre(lat, lon),
                self.client.fetch_nearest_waste_facility(lat, lon),
                self.client.fetch_nearest_dog_park(lat, lon),
                self.client.fetch_public_holidays(),
                self.client.fetch_school_holidays(),
                return_exceptions=True,
            ),
        )

        waste_res, da_res, proj_res, burn_res, prof_res = batch_a
        evac_res, wf_res, dog_res, pub_res, sch_res = batch_b

        all_results: tuple[tuple[str, Any], ...] = (
            ("waste", waste_res),
            ("development_applications", da_res),
            ("capital_projects", proj_res),
            ("planned_burns", burn_res),
            ("property_profile", prof_res),
            ("nearest_evac_centre", evac_res),
            ("nearest_waste_facility", wf_res),
            ("nearest_dog_park", dog_res),
            ("public_holidays", pub_res),
            ("school_holidays", sch_res),
        )
        failures = 0
        for label, res in all_results:
            if isinstance(res, BaseException):
                failures += 1
                _LOGGER.warning(
                    "Moreton Bay community source %s failed: %s", label, res
                )

        if failures == len(all_results):
            raise UpdateFailed("All Moreton Bay community data sources failed")

        return CommunityData(
            waste=prev.waste if isinstance(waste_res, BaseException) else waste_res,
            development_applications=(
                prev.development_applications
                if isinstance(da_res, BaseException)
                else tuple(da_res)
            ),
            capital_projects=(
                prev.capital_projects
                if isinstance(proj_res, BaseException)
                else tuple(proj_res)
            ),
            planned_burns=(
                prev.planned_burns
                if isinstance(burn_res, BaseException)
                else tuple(burn_res)
            ),
            property_profile=(
                prev.property_profile
                if isinstance(prof_res, BaseException)
                else prof_res
            ),
            nearest_evac_centre=(
                prev.nearest_evac_centre
                if isinstance(evac_res, BaseException)
                else evac_res
            ),
            nearest_waste_facility=(
                prev.nearest_waste_facility
                if isinstance(wf_res, BaseException)
                else wf_res
            ),
            nearest_dog_park=(
                prev.nearest_dog_park
                if isinstance(dog_res, BaseException)
                else dog_res
            ),
            public_holidays=(
                prev.public_holidays
                if isinstance(pub_res, BaseException)
                else tuple(pub_res)
            ),
            school_holidays=(
                prev.school_holidays
                if isinstance(sch_res, BaseException)
                else tuple(sch_res)
            ),
        )
