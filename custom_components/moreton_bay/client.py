"""Async API client for City of Moreton Bay and QLD Open Data feeds.

All endpoints queried by this client are public, token-free feeds verified live:
- City of Moreton Bay ArcGIS Hub (org ``152ojN3Ts9H3cdtl``)
- Queensland Fire Department (QFD) live bushfire warnings GeoJSON
- QLD DESI coastal storm-tide and wave-buoy 7-day CSV feeds
- Seqwater dam levels page
- Nager.Date Australian public holidays JSON (filtered to QLD)
- Queensland Department of Education school holidays ICS
"""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import re
from datetime import UTC, date, datetime, timedelta
from html.parser import HTMLParser
from typing import Any

from aiohttp import ClientError, ClientResponseError, ClientSession, ClientTimeout

from .const import (
    HTTP_MAX_RETRIES,
    HTTP_RETRY_BASE_DELAY,
    HTTP_TIMEOUT_SECONDS,
    MAX_CONCURRENT_REQUESTS,
    QLD_COUNTY_CODE,
    QLD_TRAFFIC_LAYERS,
    RETRYABLE_STATUS_CODES,
    SEQWATER_TARGET_DAMS,
    STORM_TIDE_SENTINEL,
    STORM_TIDE_SITES,
    URL_CAPITAL_PROJECTS,
    URL_DEV_APPLICATIONS,
    URL_DISASTER_ALL,
    URL_DISASTER_OPEN,
    URL_DIVISIONS,
    URL_DOG_PARKS,
    URL_HAZARD_BUSHFIRE,
    URL_HAZARD_FLOOD,
    URL_HAZARD_LANDSLIDE,
    URL_HAZARD_OVERLAND_FLOW,
    URL_HAZARD_STORM_TIDE,
    URL_NAGER_HOLIDAYS,
    URL_PLANNED_BURNS,
    URL_PLANNING_ZONES,
    URL_QFD_BUSHFIRE,
    URL_QLD_SCHOOL_HOLIDAYS_ICS,
    URL_QLD_TRAFFIC_BASE,
    URL_RAINFALL,
    URL_ROAD_CLOSURES,
    URL_SANDBAG_OPEN,
    URL_SEQWATER_DAMS,
    URL_STORM_TIDES_CSV,
    URL_SUBURBS,
    URL_WASTE,
    URL_WASTE_FACILITIES,
    URL_WATER_LEVEL,
    URL_WAVE_BUOYS_CSV,
    USER_AGENT,
    WAVE_BUOY_SENTINEL,
    WAVE_BUOY_SITES,
)
from .models import (
    BushfireWarning,
    CapitalProject,
    DamLevel,
    DevelopmentApplication,
    DisasterFacility,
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
from .proximity import bbox_envelope_str, feature_centroid, haversine_km

_LOGGER = logging.getLogger(__name__)

_WASTE_OUT_FIELDS = (
    "ADDRESS,Bin_Day,Recycle_Week,Suburb,Road,House_No,Unit_No,lot,plan_"
)


class MoretonBayApiError(Exception):
    """Raised when an upstream Moreton Bay or QLD Open Data request fails."""


def _escape_sql(value: str) -> str:
    """Escape single quotes for ArcGIS SQL WHERE clauses."""
    return value.replace("'", "''")


_STREET_SUFFIX_EXPAND: dict[str, str] = {
    "AVE": "AVENUE",
    "BLVD": "BOULEVARD",
    "CCT": "CIRCUIT",
    "CL": "CLOSE",
    "CRES": "CRESCENT",
    "CT": "COURT",
    "DR": "DRIVE",
    "ESP": "ESPLANADE",
    "GR": "GROVE",
    "HWY": "HIGHWAY",
    "LN": "LANE",
    "PDE": "PARADE",
    "PL": "PLACE",
    "RD": "ROAD",
    "SQ": "SQUARE",
    "ST": "STREET",
    "TCE": "TERRACE",
}


def normalise_address(address: str) -> str:
    """Normalise an address string for the Council ADDRESS field."""
    return " ".join(address.upper().replace(",", " ").strip().split())


def expand_street_suffixes(address: str) -> str:
    """Expand common abbreviated street suffixes to match MBRC_Waste."""
    tokens = normalise_address(address).split()
    return " ".join(_STREET_SUFFIX_EXPAND.get(tok, tok) for tok in tokens)


def build_where_clause(address: str) -> str:
    """Build an ArcGIS WHERE clause for an exact address match."""
    escaped = _escape_sql(normalise_address(address))
    return f"upper(ADDRESS) = '{escaped}'"


def _clean_str(value: Any) -> str | None:
    """Return a stripped non-empty string, or None."""
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _clean_float(value: Any, *, sentinel: float | None = None) -> float | None:
    """Parse a float, returning None on invalid values or sentinels."""
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if sentinel is not None and parsed <= sentinel:
        return None
    return parsed


def _clean_int(value: Any) -> int | None:
    """Parse an integer, returning None on invalid values."""
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _parse_arcgis_timestamp(value: Any) -> datetime | None:
    """Parse an ArcGIS epoch-ms timestamp or ISO datetime string to UTC datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        # ArcGIS returns milliseconds since epoch.
        seconds = float(value) / 1000.0 if abs(float(value)) > 1e11 else float(value)
        try:
            return datetime.fromtimestamp(seconds, tz=UTC)
        except (OSError, OverflowError, ValueError):
            return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
        except ValueError:
            return None
    return None


def _format_arcgis_date(value: Any) -> str | None:
    """Format an ArcGIS epoch-ms or string date as ISO string."""
    dt = _parse_arcgis_timestamp(value)
    if dt is not None:
        return dt.isoformat()
    return _clean_str(value)


def parse_waste_feature(attributes: dict[str, Any]) -> WasteProperty:
    """Build a :class:`WasteProperty` from ArcGIS feature attributes."""
    lot = _clean_str(attributes.get("lot"))
    plan = _clean_str(attributes.get("plan_"))
    lot_plan = f"{lot}/{plan}" if lot and plan else (lot or plan)
    return WasteProperty(
        address=_clean_str(attributes.get("ADDRESS")) or "",
        bin_day=_clean_str(attributes.get("Bin_Day")),
        recycle_week=_clean_str(attributes.get("Recycle_Week")),
        suburb=_clean_str(attributes.get("Suburb")),
        road=_clean_str(attributes.get("Road")),
        house_no=_clean_str(attributes.get("House_No")),
        unit_no=_clean_str(attributes.get("Unit_No")),
        lot_plan=lot_plan,
    )


def parse_bushfire_geojson(
    payload: dict[str, Any],
    lat: float,
    lon: float,
    radius_km: float,
) -> list[BushfireWarning]:
    """Parse QFD bushfire GeoJSON FeatureCollection and filter by *radius_km*."""
    warnings: list[BushfireWarning] = []
    for feature in payload.get("features") or []:
        props = feature.get("properties") or {}
        centroid = feature_centroid(feature.get("geometry"))
        if centroid is None:
            continue
        feat_lat, feat_lon = centroid
        distance = haversine_km(lat, lon, feat_lat, feat_lon)
        if distance > radius_km:
            continue
        unique_id = (
            _clean_str(props.get("UniqueID"))
            or _clean_str(props.get("id"))
            or f"qfd_{round(feat_lat, 4)}_{round(feat_lon, 4)}"
        )
        title = _clean_str(props.get("WarningTitle")) or "Bushfire Warning"
        level = _clean_str(props.get("WarningLevel")) or "Advice"
        warnings.append(
            BushfireWarning(
                unique_id=unique_id,
                title=title,
                level=level,
                call_to_action=_clean_str(props.get("CallToAction")),
                text=_clean_str(props.get("WarningText")),
                latitude=feat_lat,
                longitude=feat_lon,
                distance_km=round(distance, 2),
            )
        )
    warnings.sort(key=lambda item: item.distance_km)
    return warnings


def _csv_dict_reader(csv_text: str) -> csv.DictReader[str]:
    """Build a DictReader skipping any DESI preamble lines before the header."""
    lines = csv_text.splitlines()
    start_idx = 0
    for idx, line in enumerate(lines):
        if line.lstrip().lower().startswith("site,"):
            start_idx = idx
            break
    return csv.DictReader(io.StringIO("\n".join(lines[start_idx:])))


def parse_storm_tides_csv(
    csv_text: str,
    lat: float,
    lon: float,
) -> StormTideReading | None:
    """Parse QLD DESI storm-tide CSV and return the nearest Moreton Bay reading."""
    reader = _csv_dict_reader(csv_text)
    latest_by_site: dict[str, StormTideReading] = {}
    for raw_row in reader:
        row = {
            (k or "").strip(): (v or "").strip()
            for k, v in raw_row.items()
            if k is not None
        }
        site = row.get("Site", "")
        if site.lower() not in STORM_TIDE_SITES:
            continue
        water_level = _clean_float(
            row.get("Water Level"), sentinel=STORM_TIDE_SENTINEL + 0.5
        )
        prediction = _clean_float(
            row.get("Prediction"), sentinel=STORM_TIDE_SENTINEL + 0.5
        )
        residual = _clean_float(row.get("Residual"), sentinel=STORM_TIDE_SENTINEL + 0.5)
        site_lat = _clean_float(row.get("Latitude"))
        site_lon = _clean_float(row.get("Longitude"))
        if site_lat is None or site_lon is None:
            continue
        if water_level is None and prediction is None:
            continue
        site_key = site.lower()
        existing = latest_by_site.get(site_key)
        # Prefer the latest row with an actual measured water level; only
        # record a prediction-only row if no measured reading was seen yet.
        if (
            water_level is None
            and existing is not None
            and existing.water_level is not None
        ):
            continue
        distance = haversine_km(lat, lon, site_lat, site_lon)
        latest_by_site[site_key] = StormTideReading(
            site=site,
            datetime_str=row.get("DateTime", ""),
            water_level=water_level,
            prediction=prediction,
            residual=residual,
            latitude=site_lat,
            longitude=site_lon,
            distance_km=round(distance, 2),
        )
    if not latest_by_site:
        return None
    return min(latest_by_site.values(), key=lambda reading: reading.distance_km)


def parse_wave_buoys_csv(
    csv_text: str,
    lat: float,
    lon: float,
) -> WaveBuoyReading | None:
    """Parse QLD DESI wave-buoy CSV and return the nearest Moreton Bay reading."""
    reader = _csv_dict_reader(csv_text)
    latest_by_site: dict[str, WaveBuoyReading] = {}
    sentinel_cutoff = WAVE_BUOY_SENTINEL + 0.5
    for raw_row in reader:
        row = {
            (k or "").strip(): (v or "").strip()
            for k, v in raw_row.items()
            if k is not None
        }
        site = row.get("Site", "")
        if site.lower() not in WAVE_BUOY_SITES:
            continue
        hs = _clean_float(row.get("Hs"), sentinel=sentinel_cutoff)
        hmax = _clean_float(row.get("Hmax"), sentinel=sentinel_cutoff)
        tp = _clean_float(row.get("Tp"), sentinel=sentinel_cutoff)
        tz = _clean_float(row.get("Tz"), sentinel=sentinel_cutoff)
        sst = _clean_float(row.get("SST"), sentinel=sentinel_cutoff)
        direction = _clean_float(row.get("Direction"), sentinel=sentinel_cutoff)
        site_lat = _clean_float(row.get("Latitude"))
        site_lon = _clean_float(row.get("Longitude"))
        if site_lat is None or site_lon is None:
            continue
        if hs is None and hmax is None and sst is None:
            continue
        distance = haversine_km(lat, lon, site_lat, site_lon)
        latest_by_site[site.lower()] = WaveBuoyReading(
            site=site,
            datetime_str=row.get("DateTime", ""),
            hs=hs,
            hmax=hmax,
            tp=tp,
            tz=tz,
            sst=sst,
            direction=direction,
            latitude=site_lat,
            longitude=site_lon,
            distance_km=round(distance, 2),
        )
    if not latest_by_site:
        return None
    return min(latest_by_site.values(), key=lambda reading: reading.distance_km)


class _SeqwaterHTMLParser(HTMLParser):
    """Lightweight stdlib HTML parser for Seqwater dam-levels rows."""

    def __init__(self) -> None:
        super().__init__()
        self._in_name = False
        self._in_pct = False
        self._buf: list[str] = []
        self._current_name: str | None = None
        self._current_pct: float | None = None
        self._current_source_id: str | None = None
        self.rows: list[tuple[str, float, str | None]] = []

    def _flush(self) -> None:
        if (
            self._current_name is not None
            and self._current_pct is not None
            and self._current_source_id is not None
        ):
            self.rows.append(
                (self._current_name, self._current_pct, self._current_source_id)
            )
        self._current_name = None
        self._current_pct = None
        self._current_source_id = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        cls = attr_map.get("class") or ""
        href = attr_map.get("href") or ""
        if tag == "li":
            self._flush()
        if "dam-levels#source=" in href and self._current_source_id is None:
            match = re.search(r"source=(\d+)", href)
            if match:
                self._current_source_id = match.group(1)
        if "dam-levels-list__name" in cls and self._current_name is None:
            self._in_name = True
            self._buf = []
        elif "dam-levels-list__current-percentage" in cls and self._current_pct is None:
            self._in_pct = True
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_name or self._in_pct:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "li":
            self._flush()
        elif self._in_name and tag == "div":
            text = " ".join("".join(self._buf).split())
            if text:
                self._current_name = text
            self._in_name = False
            self._buf = []
        elif self._in_pct and tag == "div":
            text = "".join(self._buf).strip()
            match = re.search(r"(\d+(?:\.\d+)?)\s*%", text)
            if match:
                self._current_pct = float(match.group(1))
            self._in_pct = False
            self._buf = []

    def close(self) -> None:
        """Flush any trailing dam row at end of document."""
        self._flush()
        super().close()


def parse_seqwater_dams_html(html_text: str) -> dict[str, DamLevel]:
    """Parse Seqwater dam-levels HTML for key Moreton Bay / SEQ dams."""
    parser = _SeqwaterHTMLParser()
    parser.feed(html_text)
    parser.close()
    dams: dict[str, DamLevel] = {}
    for dam_name, pct, source_id in parser.rows:
        lowered = dam_name.lower()
        for key, target in SEQWATER_TARGET_DAMS.items():
            if target.lower() in lowered and key not in dams:
                dams[key] = DamLevel(
                    key=key,
                    name=dam_name,
                    percentage=pct,
                    source_id=source_id,
                )
    return dams


def parse_nager_holidays(payload: list[dict[str, Any]]) -> list[HolidayEvent]:
    """Parse Nager.Date Australian public holidays filtered to Queensland."""
    events: list[HolidayEvent] = []
    for item in payload:
        is_global = bool(item.get("global"))
        counties = item.get("counties") or []
        if not is_global and QLD_COUNTY_CODE not in counties:
            continue
        raw_date = _clean_str(item.get("date"))
        if not raw_date:
            continue
        try:
            start = date.fromisoformat(raw_date)
        except ValueError:
            continue
        name = (
            _clean_str(item.get("localName"))
            or _clean_str(item.get("name"))
            or "Public Holiday"
        )
        events.append(
            HolidayEvent(
                name=name,
                start_date=start,
                end_date=start + timedelta(days=1),
                kind="public",
                description="Queensland public holiday",
            )
        )
    events.sort(key=lambda ev: (ev.start_date, ev.name))
    return events


def _parse_ics_date(raw: str) -> date | None:
    """Parse an ICS DATE or DATE-TIME value (e.g. ``20260403``)."""
    digits = raw.strip().split("T", 1)[0].replace("-", "")
    if len(digits) < 8 or not digits[:8].isdigit():
        return None
    try:
        return date(int(digits[0:4]), int(digits[4:6]), int(digits[6:8]))
    except ValueError:
        return None


def parse_school_holidays_ics(ics_text: str) -> list[HolidayEvent]:
    """Parse QLD Department of Education school holidays ICS into events."""
    # Unfold RFC 5545 folded lines (CRLF + space/tab).
    unfolded = re.sub(r"\r?\n[ \t]", "", ics_text)
    events: list[HolidayEvent] = []
    in_event = False
    summary = ""
    description = ""
    dtstart: date | None = None
    dtend: date | None = None

    for raw_line in unfolded.splitlines():
        line = raw_line.strip()
        if line == "BEGIN:VEVENT":
            in_event = True
            summary = ""
            description = ""
            dtstart = None
            dtend = None
            continue
        if line == "END:VEVENT":
            if (
                in_event
                and summary
                and "school holiday" in summary.lower()
                and dtstart is not None
            ):
                end = (
                    dtend
                    if dtend is not None and dtend > dtstart
                    else dtstart + timedelta(days=1)
                )
                events.append(
                    HolidayEvent(
                        name=summary,
                        start_date=dtstart,
                        end_date=end,
                        kind="school",
                        description=description,
                    )
                )
            in_event = False
            continue
        if not in_event or ":" not in line:
            continue
        prop, value = line.split(":", 1)
        prop_name = prop.split(";", 1)[0].upper()
        if prop_name == "SUMMARY":
            summary = value.replace("\\,", ",").replace("\\n", " ").strip()
        elif prop_name == "DESCRIPTION":
            description = value.replace("\\,", ",").replace("\\n", " ").strip()
        elif prop_name == "DTSTART":
            dtstart = _parse_ics_date(value)
        elif prop_name == "DTEND":
            dtend = _parse_ics_date(value)

    events.sort(key=lambda ev: (ev.start_date, ev.name))
    return events


class MoretonBayClient:
    """Async HTTP client for City of Moreton Bay and QLD Open Data endpoints."""

    def __init__(self, session: ClientSession) -> None:
        """Initialise with a shared aiohttp session."""
        self._session = session
        self._timeout = ClientTimeout(total=HTTP_TIMEOUT_SECONDS)
        self._semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

    async def _request(
        self,
        url: str,
        *,
        params: dict[str, str] | None = None,
        expect_json: bool = True,
    ) -> Any:
        """Perform a bounded HTTP GET with retries on transient errors."""
        headers = {"User-Agent": USER_AGENT}
        last_error: BaseException | None = None
        for attempt in range(HTTP_MAX_RETRIES + 1):
            try:
                async with (
                    self._semaphore,
                    self._session.get(
                        url,
                        params=params,
                        timeout=self._timeout,
                        headers=headers,
                    ) as response,
                ):
                    if (
                        response.status in RETRYABLE_STATUS_CODES
                        and attempt < HTTP_MAX_RETRIES
                    ):
                        await asyncio.sleep(HTTP_RETRY_BASE_DELAY * (2**attempt))
                        continue
                    response.raise_for_status()
                    if expect_json:
                        return await response.json(content_type=None)
                    return await response.text()
            except ClientResponseError as err:
                if err.status in RETRYABLE_STATUS_CODES and attempt < HTTP_MAX_RETRIES:
                    last_error = err
                    await asyncio.sleep(HTTP_RETRY_BASE_DELAY * (2**attempt))
                    continue
                raise MoretonBayApiError(f"Request failed for {url}: {err}") from err
            except (ClientError, TimeoutError, ValueError) as err:
                last_error = err
                if attempt < HTTP_MAX_RETRIES:
                    await asyncio.sleep(HTTP_RETRY_BASE_DELAY * (2**attempt))
                    continue
                raise MoretonBayApiError(f"Request failed for {url}: {err}") from err
        raise MoretonBayApiError(f"Request failed for {url}: {last_error}")

    async def _get_json(
        self,
        url: str,
        params: dict[str, str] | None = None,
    ) -> Any:
        """Perform a bounded, timed HTTP GET and decode JSON."""
        return await self._request(url, params=params, expect_json=True)

    async def _get_text(
        self,
        url: str,
        params: dict[str, str] | None = None,
    ) -> str:
        """Perform a bounded, timed HTTP GET and return text."""
        return str(await self._request(url, params=params, expect_json=False))

    async def _arcgis_query(
        self,
        url: str,
        params: dict[str, str],
    ) -> list[dict[str, Any]]:
        """Execute an ArcGIS FeatureServer ``/query`` call and return features."""
        merged = dict(params)
        merged.setdefault("f", "json")
        payload = await self._get_json(url, params=merged)
        if not isinstance(payload, dict):
            raise MoretonBayApiError(f"Unexpected non-object payload from {url}")
        if "error" in payload:
            err_info = payload["error"]
            msg = (
                err_info.get("message") if isinstance(err_info, dict) else str(err_info)
            )
            raise MoretonBayApiError(f"ArcGIS error from {url}: {msg}")
        features = payload.get("features")
        if not isinstance(features, list):
            return []
        return [dict(item) for item in features if isinstance(item, dict)]

    # ------------------------------------------------------------------
    # Waste collection & config-flow lookup helpers
    # ------------------------------------------------------------------

    async def fetch_waste_for_point(
        self, lat: float, lon: float
    ) -> WasteProperty | None:
        """Find the waste property intersecting ``(lat, lon)``, with 50 m fallback."""
        features = await self._arcgis_query(
            URL_WASTE,
            {
                "geometry": f"{lon},{lat}",
                "geometryType": "esriGeometryPoint",
                "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": _WASTE_OUT_FIELDS,
                "returnGeometry": "false",
                "resultRecordCount": "5",
            },
        )
        if features:
            return parse_waste_feature(features[0].get("attributes") or {})

        # Fallback: home pin may land on street/verge; search within 50 m.
        nearby = await self._arcgis_query(
            URL_WASTE,
            {
                "geometry": f"{lon},{lat}",
                "geometryType": "esriGeometryPoint",
                "inSR": "4326",
                "outSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "distance": "50",
                "units": "esriSRUnit_Meter",
                "outFields": _WASTE_OUT_FIELDS,
                "returnGeometry": "true",
                "resultRecordCount": "20",
            },
        )
        if not nearby:
            return None

        best_feature: dict[str, Any] | None = None
        best_dist = float("inf")
        for feat in nearby:
            centroid = feature_centroid(feat.get("geometry"))
            if centroid is None:
                continue
            dist = haversine_km(lat, lon, centroid[0], centroid[1])
            if dist < best_dist:
                best_dist = dist
                best_feature = feat
        chosen = best_feature or nearby[0]
        return parse_waste_feature(chosen.get("attributes") or {})

    async def fetch_waste_property(self, address: str) -> WasteProperty | None:
        """Fetch waste schedule (exact match, LIKE, then expanded street suffixes)."""
        normalised = normalise_address(address)
        if not normalised:
            return None
        candidates = [normalised]
        expanded = expand_street_suffixes(normalised)
        if expanded != normalised:
            candidates.append(expanded)
        for candidate in candidates:
            features = await self._arcgis_query(
                URL_WASTE,
                {
                    "where": build_where_clause(candidate),
                    "outFields": _WASTE_OUT_FIELDS,
                    "returnGeometry": "false",
                    "resultRecordCount": "5",
                },
            )
            if not features:
                escaped = _escape_sql(candidate)
                features = await self._arcgis_query(
                    URL_WASTE,
                    {
                        "where": f"upper(ADDRESS) LIKE '%{escaped}%'",
                        "outFields": _WASTE_OUT_FIELDS,
                        "returnGeometry": "false",
                        "resultRecordCount": "5",
                    },
                )
            if features:
                return parse_waste_feature(features[0].get("attributes") or {})
        return None

    async def _fetch_distinct_waste_field(
        self, where: str, field: str, limit: int = 500
    ) -> list[str]:
        """Return distinct sorted non-empty values for *field* from MBRC_Waste."""
        features = await self._arcgis_query(
            URL_WASTE,
            {
                "where": where,
                "outFields": field,
                "returnGeometry": "false",
                "returnDistinctValues": "true",
                "orderByFields": field,
                "resultRecordCount": str(limit),
            },
        )
        seen: list[str] = []
        for feat in features:
            val = _clean_str((feat.get("attributes") or {}).get(field))
            if val and val not in seen:
                seen.append(val)
        return seen

    async def search_waste_addresses(self, query: str, limit: int = 20) -> list[str]:
        """Search matching Council ADDRESS strings for autocomplete/config flow."""
        needle = normalise_address(query)
        if not needle:
            return []
        escaped = _escape_sql(needle)
        return await self._fetch_distinct_waste_field(
            f"upper(ADDRESS) LIKE '%{escaped}%'", "ADDRESS", limit=limit
        )

    async def list_suburbs(self) -> list[str]:
        """List all distinct suburbs in the Moreton Bay waste layer."""
        return await self._fetch_distinct_waste_field("1=1", "Suburb", limit=500)

    async def list_streets(self, suburb: str) -> list[str]:
        """List distinct street names within *suburb*."""
        escaped = _escape_sql(suburb.strip())
        return await self._fetch_distinct_waste_field(
            f"Suburb='{escaped}'", "Road", limit=500
        )

    async def list_houses(self, suburb: str, street: str) -> list[str]:
        """List distinct house numbers on *street* in *suburb*."""
        esc_suburb = _escape_sql(suburb.strip())
        esc_street = _escape_sql(street.strip())
        return await self._fetch_distinct_waste_field(
            f"Suburb='{esc_suburb}' AND Road='{esc_street}'",
            "House_No",
            limit=500,
        )

    # ------------------------------------------------------------------
    # Live rainfall & creek/river water-level gauges
    # ------------------------------------------------------------------

    async def fetch_nearest_rain_gauge(
        self, lat: float, lon: float
    ) -> RainGauge | None:
        """Fetch live Council rain gauges and return the nearest to ``(lat, lon)``."""
        features = await self._arcgis_query(
            URL_RAINFALL,
            {
                "where": "1=1",
                "outFields": (
                    "SiteName,SiteCode,SUBURB,Latitude,Longitude,"
                    "Rainfall_01hr,Rainfall_03hr,Rainfall_06hr,"
                    "Rainfall_12hr,Rainfall_24hr,Last_Reading_Time"
                ),
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "200",
            },
        )
        best: RainGauge | None = None
        for feat in features:
            attrs = feat.get("attributes") or {}
            g_lat = _clean_float(attrs.get("Latitude"))
            g_lon = _clean_float(attrs.get("Longitude"))
            if g_lat is None or g_lon is None:
                centroid = feature_centroid(feat.get("geometry"))
                if centroid is None:
                    continue
                g_lat, g_lon = centroid
            dist = haversine_km(lat, lon, g_lat, g_lon)
            if best is not None and dist >= best.distance_km:
                continue
            best = RainGauge(
                site_name=_clean_str(attrs.get("SiteName")) or "Unknown Gauge",
                site_code=_clean_str(attrs.get("SiteCode")),
                suburb=_clean_str(attrs.get("SUBURB")),
                latitude=g_lat,
                longitude=g_lon,
                distance_km=round(dist, 2),
                rainfall_1h=_clean_float(attrs.get("Rainfall_01hr")),
                rainfall_3h=_clean_float(attrs.get("Rainfall_03hr")),
                rainfall_6h=_clean_float(attrs.get("Rainfall_06hr")),
                rainfall_12h=_clean_float(attrs.get("Rainfall_12hr")),
                rainfall_24h=_clean_float(attrs.get("Rainfall_24hr")),
                last_reading_time=_parse_arcgis_timestamp(
                    attrs.get("Last_Reading_Time")
                ),
            )
        return best

    async def fetch_nearest_water_gauge(
        self, lat: float, lon: float
    ) -> WaterLevelGauge | None:
        """Fetch all live Council water-level gauges and return the nearest."""
        features = await self._arcgis_query(
            URL_WATER_LEVEL,
            {
                "where": "1=1",
                "outFields": (
                    "SiteName,SUBURB,Latitude,Longitude,WaterLevel,"
                    "MinorFloodLevel,ModerateFloodLevel,MajorFloodLevel,"
                    "ExtremeFloodLevel,StatusID,LastReadingDate"
                ),
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "200",
            },
        )
        best: WaterLevelGauge | None = None
        for feat in features:
            attrs = feat.get("attributes") or {}
            g_lat = _clean_float(attrs.get("Latitude"))
            g_lon = _clean_float(attrs.get("Longitude"))
            if g_lat is None or g_lon is None:
                centroid = feature_centroid(feat.get("geometry"))
                if centroid is None:
                    continue
                g_lat, g_lon = centroid
            dist = haversine_km(lat, lon, g_lat, g_lon)
            if best is not None and dist >= best.distance_km:
                continue
            water_level = _clean_float(attrs.get("WaterLevel"))
            minor = _clean_float(attrs.get("MinorFloodLevel"))
            moderate = _clean_float(attrs.get("ModerateFloodLevel"))
            major = _clean_float(attrs.get("MajorFloodLevel"))
            extreme = _clean_float(attrs.get("ExtremeFloodLevel"))
            status_id = _clean_int(attrs.get("StatusID"))
            is_alert = bool(
                (
                    minor is not None
                    and minor > 0
                    and water_level is not None
                    and water_level >= minor
                )
                or (status_id is not None and status_id > 1)
            )
            flood_margin = (
                round(minor - water_level, 3)
                if minor is not None and minor > 0 and water_level is not None
                else None
            )
            best = WaterLevelGauge(
                site_name=_clean_str(attrs.get("SiteName")) or "Unknown Gauge",
                suburb=_clean_str(attrs.get("SUBURB")),
                latitude=g_lat,
                longitude=g_lon,
                distance_km=round(dist, 2),
                water_level=water_level,
                minor_flood_level=minor,
                moderate_flood_level=moderate,
                major_flood_level=major,
                extreme_flood_level=extreme,
                status_id=status_id,
                is_flood_alert=is_alert,
                flood_margin=flood_margin,
                last_reading_time=_parse_arcgis_timestamp(attrs.get("LastReadingDate")),
            )
        return best

    # ------------------------------------------------------------------
    # QFD live bushfire warnings
    # ------------------------------------------------------------------

    async def fetch_bushfire_warnings(
        self, lat: float, lon: float, radius_km: float
    ) -> list[BushfireWarning]:
        """Fetch live QFD bushfire warnings within *radius_km* of ``(lat, lon)``."""
        payload = await self._get_json(URL_QFD_BUSHFIRE)
        if not isinstance(payload, dict):
            return []
        return parse_bushfire_geojson(payload, lat, lon, radius_km)

    # ------------------------------------------------------------------
    # Road closures & QLDTraffic mirror
    # ------------------------------------------------------------------

    async def _fetch_council_road_closures(
        self, lat: float, lon: float, radius_km: float
    ) -> list[RoadIncident]:
        """Fetch active Council road closures within *radius_km*."""
        features = await self._arcgis_query(
            URL_ROAD_CLOSURES,
            {
                "where": "STATUS<>'Open'",
                "outFields": "ID,STATUS,REASON,ROAD,DESCRIPTION,SUBURB,UPDATETIME,TMR",
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "500",
            },
        )
        incidents: list[RoadIncident] = []
        for feat in features:
            centroid = feature_centroid(feat.get("geometry"))
            if centroid is None:
                continue
            feat_lat, feat_lon = centroid
            dist = haversine_km(lat, lon, feat_lat, feat_lon)
            if dist > radius_km:
                continue
            attrs = feat.get("attributes") or {}
            road = _clean_str(attrs.get("ROAD"))
            suburb = _clean_str(attrs.get("SUBURB"))
            reason = _clean_str(attrs.get("REASON"))
            status = _clean_str(attrs.get("STATUS"))
            inc_id = _clean_str(attrs.get("ID")) or (
                f"cmb_{road or 'road'}_{round(feat_lat, 4)}_{round(feat_lon, 4)}"
            )
            title = road or _clean_str(attrs.get("DESCRIPTION")) or "Road Closure"
            if suburb and suburb.lower() not in title.lower():
                title = f"{title}, {suburb}"
            incidents.append(
                RoadIncident(
                    incident_id=inc_id,
                    source="council",
                    title=title,
                    road=road,
                    suburb=suburb,
                    status=status,
                    reason=reason,
                    event_type=reason or "Road Closure",
                    impact_type=status,
                    delay=None,
                    description=_clean_str(attrs.get("DESCRIPTION")),
                    advice=None,
                    latitude=feat_lat,
                    longitude=feat_lon,
                    distance_km=round(dist, 2),
                    last_updated=_format_arcgis_date(attrs.get("UPDATETIME")),
                )
            )
        return incidents

    async def _fetch_qld_traffic_layer(
        self, layer_id: int, lat: float, lon: float, radius_km: float
    ) -> list[RoadIncident]:
        """Fetch one QLDTraffic mirror layer (0=Point, 1=MultiPoint, 2=Line)."""
        url = f"{URL_QLD_TRAFFIC_BASE}/{layer_id}/query"
        features = await self._arcgis_query(
            url,
            {
                "geometry": bbox_envelope_str(lat, lon, radius_km),
                "geometryType": "esriGeometryEnvelope",
                "inSR": "4326",
                "outSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": (
                    "id,event_type,event_subtype,impact_impact_type,impact_delay,"
                    "description,advice,road_summary_road_name,road_summary_locality,"
                    "last_updated"
                ),
                "returnGeometry": "true",
                "resultRecordCount": "200",
            },
        )
        incidents: list[RoadIncident] = []
        for feat in features:
            centroid = feature_centroid(feat.get("geometry"))
            if centroid is None:
                continue
            feat_lat, feat_lon = centroid
            dist = haversine_km(lat, lon, feat_lat, feat_lon)
            if dist > radius_km:
                continue
            attrs = feat.get("attributes") or {}
            road = _clean_str(attrs.get("road_summary_road_name"))
            suburb = _clean_str(attrs.get("road_summary_locality"))
            event_type = _clean_str(attrs.get("event_type"))
            subtype = _clean_str(attrs.get("event_subtype"))
            impact = _clean_str(attrs.get("impact_impact_type"))
            inc_id = _clean_str(attrs.get("id")) or (
                f"qldt_{layer_id}_{round(feat_lat, 4)}_{round(feat_lon, 4)}"
            )
            title = road or event_type or "Traffic Incident"
            if event_type and road:
                title = f"{event_type}: {road}"
            incidents.append(
                RoadIncident(
                    incident_id=inc_id,
                    source="qldtraffic",
                    title=title,
                    road=road,
                    suburb=suburb,
                    status=impact,
                    reason=subtype or event_type,
                    event_type=event_type,
                    impact_type=impact,
                    delay=_clean_str(attrs.get("impact_delay")),
                    description=_clean_str(attrs.get("description")),
                    advice=_clean_str(attrs.get("advice")),
                    latitude=feat_lat,
                    longitude=feat_lon,
                    distance_km=round(dist, 2),
                    last_updated=_format_arcgis_date(attrs.get("last_updated")),
                )
            )
        return incidents

    async def fetch_road_incidents(
        self, lat: float, lon: float, radius_km: float
    ) -> list[RoadIncident]:
        """Fetch deduplicated Council road closures and QLDTraffic incidents."""
        tasks = [
            self._fetch_council_road_closures(lat, lon, radius_km),
            *(
                self._fetch_qld_traffic_layer(layer_id, lat, lon, radius_km)
                for layer_id in QLD_TRAFFIC_LAYERS
            ),
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        combined: list[RoadIncident] = []
        errors: list[BaseException] = []
        for res in results:
            if isinstance(res, BaseException):
                errors.append(res)
            else:
                combined.extend(res)
        if len(errors) == len(results):
            raise MoretonBayApiError(f"All road incident queries failed: {errors[0]}")

        dedup: dict[tuple[str, str], RoadIncident] = {}
        for inc in combined:
            key = (inc.source, inc.incident_id)
            existing = dedup.get(key)
            if existing is None or inc.distance_km < existing.distance_km:
                dedup[key] = inc
        return sorted(dedup.values(), key=lambda item: item.distance_km)

    # ------------------------------------------------------------------
    # Disaster facilities, sandbag stations & evacuation centres
    # ------------------------------------------------------------------

    def _parse_facility(
        self,
        feat: dict[str, Any],
        lat: float,
        lon: float,
    ) -> DisasterFacility | None:
        """Convert an ArcGIS disaster facility feature to :class:`DisasterFacility`."""
        centroid = feature_centroid(feat.get("geometry"))
        if centroid is None:
            return None
        feat_lat, feat_lon = centroid
        dist = haversine_km(lat, lon, feat_lat, feat_lon)
        attrs = feat.get("attributes") or {}
        name = _clean_str(attrs.get("Name") or attrs.get("NAME")) or "Disaster Facility"
        return DisasterFacility(
            name=name,
            facility_type=_clean_str(attrs.get("Type") or attrs.get("TYPE")),
            suburb=_clean_str(attrs.get("Suburb") or attrs.get("SUBURB")),
            address=_clean_str(attrs.get("Address") or attrs.get("ADDRESS")),
            status=_clean_str(attrs.get("Status") or attrs.get("STATUS")),
            capacity=_clean_str(attrs.get("Capacity") or attrs.get("CAPACITY")),
            details=_clean_str(attrs.get("Details") or attrs.get("DETAILS")),
            latitude=feat_lat,
            longitude=feat_lon,
            distance_km=round(dist, 2),
        )

    async def fetch_open_disaster_facilities(
        self, lat: float, lon: float
    ) -> list[DisasterFacility]:
        """Fetch currently open disaster facilities and sandbag stations."""
        params = {
            "where": "1=1",
            "outFields": "*",
            "returnGeometry": "true",
            "outSR": "4326",
            "resultRecordCount": "200",
        }
        results = await asyncio.gather(
            self._arcgis_query(URL_DISASTER_OPEN, params),
            self._arcgis_query(URL_SANDBAG_OPEN, params),
            return_exceptions=True,
        )
        raw_features: list[dict[str, Any]] = []
        errors: list[BaseException] = []
        for res in results:
            if isinstance(res, BaseException):
                errors.append(res)
            else:
                raw_features.extend(res)
        if len(errors) == len(results):
            raise MoretonBayApiError(
                f"All open disaster facility queries failed: {errors[0]}"
            )

        dedup: dict[tuple[str, str], DisasterFacility] = {}
        for feat in raw_features:
            facility = self._parse_facility(feat, lat, lon)
            if facility is None:
                continue
            key = (facility.name.lower(), (facility.address or "").lower())
            if key not in dedup or facility.distance_km < dedup[key].distance_km:
                dedup[key] = facility
        return sorted(dedup.values(), key=lambda item: item.distance_km)

    async def fetch_nearest_evac_centre(
        self, lat: float, lon: float
    ) -> DisasterFacility | None:
        """Find the nearest evacuation centre / disaster facility to ``(lat, lon)``."""
        features = await self._arcgis_query(
            URL_DISASTER_ALL,
            {
                "where": "1=1",
                "outFields": "Type,Name,Suburb,Address,Details,Status,Capacity",
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "200",
            },
        )
        facilities = [
            fac
            for feat in features
            if (fac := self._parse_facility(feat, lat, lon)) is not None
        ]
        if not facilities:
            return None
        return min(facilities, key=lambda item: item.distance_km)

    # ------------------------------------------------------------------
    # QLD DESI storm tides & wave buoys
    # ------------------------------------------------------------------

    async def fetch_storm_tide(self, lat: float, lon: float) -> StormTideReading | None:
        """Fetch QLD DESI 7-day storm-tide CSV and return nearest Moreton Bay site."""
        csv_text = await self._get_text(URL_STORM_TIDES_CSV)
        return parse_storm_tides_csv(csv_text, lat, lon)

    async def fetch_wave_buoy(self, lat: float, lon: float) -> WaveBuoyReading | None:
        """Fetch QLD DESI 7-day wave-buoy CSV and return nearest Moreton Bay buoy."""
        csv_text = await self._get_text(URL_WAVE_BUOYS_CSV)
        return parse_wave_buoys_csv(csv_text, lat, lon)

    # ------------------------------------------------------------------
    # Seqwater dam levels
    # ------------------------------------------------------------------

    async def fetch_dam_levels(self) -> dict[str, DamLevel]:
        """Fetch Seqwater dam levels HTML and parse key local/SEQ dams."""
        html_text = await self._get_text(URL_SEQWATER_DAMS)
        return parse_seqwater_dams_html(html_text)

    # ------------------------------------------------------------------
    # QLD public holidays & school holidays
    # ------------------------------------------------------------------

    async def fetch_public_holidays(
        self, year: int | None = None
    ) -> list[HolidayEvent]:
        """Fetch QLD public holidays for *year* and *year + 1*."""
        base_year = year if year is not None else datetime.now(tz=UTC).year
        results = await asyncio.gather(
            self._get_json(URL_NAGER_HOLIDAYS.format(year=base_year)),
            self._get_json(URL_NAGER_HOLIDAYS.format(year=base_year + 1)),
            return_exceptions=True,
        )
        events: list[HolidayEvent] = []
        errors: list[BaseException] = []
        for res in results:
            if isinstance(res, BaseException):
                errors.append(res)
            elif isinstance(res, list):
                events.extend(parse_nager_holidays(res))
        if len(errors) == len(results):
            raise MoretonBayApiError(f"Public holiday fetch failed: {errors[0]}")
        events.sort(key=lambda ev: (ev.start_date, ev.name))
        return events

    async def fetch_school_holidays(self) -> list[HolidayEvent]:
        """Fetch and parse QLD state school holidays ICS feed."""
        ics_text = await self._get_text(URL_QLD_SCHOOL_HOLIDAYS_ICS)
        return parse_school_holidays_ics(ics_text)

    # ------------------------------------------------------------------
    # Community: DAs, capital projects, planned burns, amenities
    # ------------------------------------------------------------------

    async def fetch_development_applications(
        self, lat: float, lon: float, radius_km: float
    ) -> list[DevelopmentApplication]:
        """Fetch nearby Council development applications within *radius_km*."""
        features = await self._arcgis_query(
            URL_DEV_APPLICATIONS,
            {
                "geometry": bbox_envelope_str(lat, lon, radius_km),
                "geometryType": "esriGeometryEnvelope",
                "inSR": "4326",
                "outSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": (
                    "FORMATTED_APPLICATION_NUMBER,DESCRIPTION,STATUS_DESCRIPTION,"
                    "LODGED_DATE,TYPE_DESCRIPTION,DA_TRACKER_URL"
                ),
                "returnGeometry": "true",
                "resultRecordCount": "200",
            },
        )
        apps: list[DevelopmentApplication] = []
        for feat in features:
            centroid = feature_centroid(feat.get("geometry"))
            if centroid is None:
                continue
            feat_lat, feat_lon = centroid
            dist = haversine_km(lat, lon, feat_lat, feat_lon)
            if dist > radius_km:
                continue
            attrs = feat.get("attributes") or {}
            apps.append(
                DevelopmentApplication(
                    application_number=(
                        _clean_str(attrs.get("FORMATTED_APPLICATION_NUMBER"))
                        or "Unknown"
                    ),
                    description=_clean_str(attrs.get("DESCRIPTION")),
                    status=_clean_str(attrs.get("STATUS_DESCRIPTION")),
                    lodged_date=_format_arcgis_date(attrs.get("LODGED_DATE")),
                    app_type=_clean_str(attrs.get("TYPE_DESCRIPTION")),
                    tracker_url=_clean_str(attrs.get("DA_TRACKER_URL")),
                    latitude=feat_lat,
                    longitude=feat_lon,
                    distance_km=round(dist, 2),
                )
            )
        apps.sort(key=lambda item: item.distance_km)
        return apps

    async def fetch_capital_projects(
        self, lat: float, lon: float, radius_km: float
    ) -> list[CapitalProject]:
        """Fetch nearby Council capital works projects within *radius_km*."""
        features = await self._arcgis_query(
            URL_CAPITAL_PROJECTS,
            {
                "geometry": bbox_envelope_str(lat, lon, radius_km),
                "geometryType": "esriGeometryEnvelope",
                "inSR": "4326",
                "outSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": "PROJECTID,TITLE,TYPE,STATUS",
                "returnGeometry": "true",
                "resultRecordCount": "200",
            },
        )
        projects: list[CapitalProject] = []
        for feat in features:
            centroid = feature_centroid(feat.get("geometry"))
            if centroid is None:
                continue
            feat_lat, feat_lon = centroid
            dist = haversine_km(lat, lon, feat_lat, feat_lon)
            if dist > radius_km:
                continue
            attrs = feat.get("attributes") or {}
            projects.append(
                CapitalProject(
                    project_id=_clean_str(attrs.get("PROJECTID")) or "Unknown",
                    title=_clean_str(attrs.get("TITLE")) or "Capital Project",
                    project_type=_clean_str(attrs.get("TYPE")),
                    status=_clean_str(attrs.get("STATUS")),
                    latitude=feat_lat,
                    longitude=feat_lon,
                    distance_km=round(dist, 2),
                )
            )
        projects.sort(key=lambda item: item.distance_km)
        return projects

    async def fetch_planned_burns(
        self, lat: float, lon: float, radius_km: float
    ) -> list[PlannedBurn]:
        """Fetch Council planned burns within *radius_km*."""
        features = await self._arcgis_query(
            URL_PLANNED_BURNS,
            {
                "where": "1=1",
                "outFields": "proposed_year,Location,Status",
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "200",
            },
        )
        burns: list[PlannedBurn] = []
        for feat in features:
            centroid = feature_centroid(feat.get("geometry"))
            if centroid is None:
                continue
            feat_lat, feat_lon = centroid
            dist = haversine_km(lat, lon, feat_lat, feat_lon)
            if dist > radius_km:
                continue
            attrs = feat.get("attributes") or {}
            burns.append(
                PlannedBurn(
                    location=_clean_str(attrs.get("Location")) or "Planned Burn",
                    status=_clean_str(attrs.get("Status")),
                    proposed_year=_clean_str(attrs.get("proposed_year")),
                    latitude=feat_lat,
                    longitude=feat_lon,
                    distance_km=round(dist, 2),
                )
            )
        burns.sort(key=lambda item: item.distance_km)
        return burns

    # ------------------------------------------------------------------
    # Property profile & planning hazard overlays
    # ------------------------------------------------------------------

    async def _query_point_attributes(
        self, url: str, lat: float, lon: float, out_fields: str
    ) -> dict[str, Any] | None:
        """Query a point-intersect polygon layer and return first feature attributes."""
        features = await self._arcgis_query(
            url,
            {
                "geometry": f"{lon},{lat}",
                "geometryType": "esriGeometryPoint",
                "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": out_fields,
                "returnGeometry": "false",
                "resultRecordCount": "5",
            },
        )
        if not features:
            return None
        return dict(features[0].get("attributes") or {})

    async def fetch_property_profile(self, lat: float, lon: float) -> PropertyProfile:
        """Query division, suburb, planning zone, and hazard overlays at a point."""
        queries = [
            self._query_point_attributes(
                URL_DIVISIONS, lat, lon, "Division,DivisionId"
            ),
            self._query_point_attributes(
                URL_SUBURBS, lat, lon, "SUBURB,LOCALITY,DISTRICT,POSTCODE"
            ),
            self._query_point_attributes(
                URL_PLANNING_ZONES, lat, lon, "LVL1_ZONE,ZONE_PREC,District,LOT_PLAN"
            ),
            self._query_point_attributes(
                URL_HAZARD_FLOOD, lat, lon, "OVL2_DESC,OVL2_CAT"
            ),
            self._query_point_attributes(
                URL_HAZARD_BUSHFIRE, lat, lon, "OVL2_DESC,OVL2_CAT"
            ),
            self._query_point_attributes(
                URL_HAZARD_STORM_TIDE, lat, lon, "OVL2_DESC,OVL2_CAT"
            ),
            self._query_point_attributes(
                URL_HAZARD_OVERLAND_FLOW, lat, lon, "OVL2_DESC,OVL2_CAT"
            ),
            self._query_point_attributes(
                URL_HAZARD_LANDSLIDE, lat, lon, "OVL2_DESC,OVL2_CAT"
            ),
        ]
        results = await asyncio.gather(*queries, return_exceptions=True)
        if all(isinstance(res, BaseException) for res in results):
            raise MoretonBayApiError(
                f"All property profile queries failed: {results[0]}"
            )

        def _attrs(idx: int) -> dict[str, Any]:
            res = results[idx]
            if isinstance(res, BaseException) or res is None:
                return {}
            return res

        def _hazard_desc(idx: int) -> str | None:
            attrs = _attrs(idx)
            return _clean_str(attrs.get("OVL2_DESC") or attrs.get("OVL2_CAT"))

        div = _attrs(0)
        sub = _attrs(1)
        zone = _attrs(2)
        return PropertyProfile(
            division=_clean_str(div.get("Division")),
            division_id=_clean_str(div.get("DivisionId")),
            suburb=_clean_str(sub.get("SUBURB") or sub.get("LOCALITY")),
            district=_clean_str(sub.get("DISTRICT") or zone.get("District")),
            postcode=_clean_str(sub.get("POSTCODE")),
            planning_zone=_clean_str(zone.get("LVL1_ZONE")),
            zone_precinct=_clean_str(zone.get("ZONE_PREC")),
            lot_plan=_clean_str(zone.get("LOT_PLAN")),
            flood_hazard=_hazard_desc(3),
            bushfire_hazard=_hazard_desc(4),
            storm_tide_hazard=_hazard_desc(5),
            overland_flow_hazard=_hazard_desc(6),
            landslide_hazard=_hazard_desc(7),
        )

    # ------------------------------------------------------------------
    # Nearest amenities: waste facility & dog park
    # ------------------------------------------------------------------

    async def fetch_nearest_waste_facility(
        self, lat: float, lon: float
    ) -> NearbyAmenity | None:
        """Find the nearest Moreton Bay waste/transfer facility."""
        features = await self._arcgis_query(
            URL_WASTE_FACILITIES,
            {
                "where": "1=1",
                "outFields": "NAME,TYPE,DETAIL",
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "100",
            },
        )
        best: NearbyAmenity | None = None
        for feat in features:
            centroid = feature_centroid(feat.get("geometry"))
            if centroid is None:
                continue
            feat_lat, feat_lon = centroid
            dist = haversine_km(lat, lon, feat_lat, feat_lon)
            if best is not None and dist >= best.distance_km:
                continue
            attrs = feat.get("attributes") or {}
            best = NearbyAmenity(
                name=_clean_str(attrs.get("NAME")) or "Waste Facility",
                amenity_type=_clean_str(attrs.get("TYPE")),
                suburb=None,
                address=None,
                detail=_clean_str(attrs.get("DETAIL")),
                latitude=feat_lat,
                longitude=feat_lon,
                distance_km=round(dist, 2),
            )
        return best

    async def fetch_nearest_dog_park(
        self, lat: float, lon: float
    ) -> NearbyAmenity | None:
        """Find the nearest off-leash dog park in City of Moreton Bay."""
        features = await self._arcgis_query(
            URL_DOG_PARKS,
            {
                "where": "1=1",
                "outFields": "Name,Suburb,Address,More_Information",
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "200",
            },
        )
        best: NearbyAmenity | None = None
        for feat in features:
            centroid = feature_centroid(feat.get("geometry"))
            if centroid is None:
                continue
            feat_lat, feat_lon = centroid
            dist = haversine_km(lat, lon, feat_lat, feat_lon)
            if best is not None and dist >= best.distance_km:
                continue
            attrs = feat.get("attributes") or {}
            best = NearbyAmenity(
                name=_clean_str(attrs.get("Name")) or "Dog Park",
                amenity_type="Off-leash dog park",
                suburb=_clean_str(attrs.get("Suburb")),
                address=_clean_str(attrs.get("Address")),
                detail=_clean_str(attrs.get("More_Information")),
                latitude=feat_lat,
                longitude=feat_lon,
                distance_km=round(dist, 2),
            )
        return best
