"""Unit tests for pure data parsers in client.py."""

from __future__ import annotations

from datetime import date

from custom_components.moreton_bay.client import (
    build_where_clause,
    expand_street_suffixes,
    normalise_address,
    parse_bushfire_geojson,
    parse_nager_holidays,
    parse_school_holidays_ics,
    parse_seqwater_dams_html,
    parse_storm_tides_csv,
    parse_waste_feature,
    parse_wave_buoys_csv,
)

REDCLIFFE_LAT = -27.2297
REDCLIFFE_LON = 153.1125


class TestAddressHelpersAndWasteParser:
    """Tests for address normalisation, SQL escaping, and parse_waste_feature."""

    def test_normalise_and_build_where_clause(self) -> None:
        assert normalise_address("  5   O'Brien  St, Redcliffe ") == (
            "5 O'BRIEN ST REDCLIFFE"
        )
        assert expand_street_suffixes("5 Creek St, Redcliffe") == (
            "5 CREEK STREET REDCLIFFE"
        )
        assert build_where_clause("5 O'Brien St") == "upper(ADDRESS) = '5 O''BRIEN ST'"

    def test_parse_waste_feature_full(self) -> None:
        prop = parse_waste_feature(
            {
                "ADDRESS": " 10 ANZAC AVENUE REDCLIFFE ",
                "Bin_Day": "TUESDAY",
                "Recycle_Week": "WEEK 1",
                "Suburb": "REDCLIFFE",
                "Road": "ANZAC AVENUE",
                "House_No": "10",
                "Unit_No": "2",
                "lot": "12",
                "plan_": "RP123456",
            }
        )
        assert prop.address == "10 ANZAC AVENUE REDCLIFFE"
        assert prop.bin_day == "TUESDAY"
        assert prop.recycle_week == "WEEK 1"
        assert prop.suburb == "REDCLIFFE"
        assert prop.road == "ANZAC AVENUE"
        assert prop.house_no == "10"
        assert prop.unit_no == "2"
        assert prop.lot_plan == "12/RP123456"

    def test_parse_waste_feature_partial_and_empty(self) -> None:
        prop = parse_waste_feature({"ADDRESS": "1 MAIN ST", "lot": "5"})
        assert prop.lot_plan == "5"
        assert prop.bin_day is None
        empty = parse_waste_feature({})
        assert empty.address == ""
        assert empty.lot_plan is None


class TestBushfireGeoJsonParser:
    """Tests for parse_bushfire_geojson."""

    def test_filters_by_radius_sorts_and_handles_polygon(self) -> None:
        payload = {
            "type": "FeatureCollection",
            "features": [
                {
                    "properties": {
                        "UniqueID": "far-1",
                        "WarningTitle": "Far Fire",
                        "WarningLevel": "Emergency Warning",
                    },
                    "geometry": {"type": "Point", "coordinates": [151.0, -25.0]},
                },
                {
                    "properties": {
                        "UniqueID": "near-poly",
                        "WarningTitle": "Narangba Grass Fire",
                        "WarningLevel": "Watch and Act",
                        "CallToAction": "Prepare to leave",
                        "WarningText": "Active fire front",
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [152.96, -27.20],
                                [152.98, -27.20],
                                [152.98, -27.22],
                                [152.96, -27.22],
                            ]
                        ],
                    },
                },
                {
                    "properties": {
                        "UniqueID": "closest-pt",
                        "WarningTitle": "Redcliffe Smoke",
                        "WarningLevel": "Advice",
                    },
                    "geometry": {"type": "Point", "coordinates": [153.10, -27.23]},
                },
                {
                    "properties": {"UniqueID": "no-geom"},
                    "geometry": None,
                },
            ],
        }
        warnings = parse_bushfire_geojson(
            payload, REDCLIFFE_LAT, REDCLIFFE_LON, radius_km=25.0
        )
        assert len(warnings) == 2
        assert warnings[0].unique_id == "closest-pt"
        assert warnings[0].level == "Advice"
        assert warnings[1].unique_id == "near-poly"
        assert warnings[1].call_to_action == "Prepare to leave"
        assert warnings[0].distance_km < warnings[1].distance_km


class TestStormTidesCsvParser:
    """Tests for parse_storm_tides_csv including -99.000 sentinel handling."""

    def test_skips_sentinel_prefers_measured_and_picks_nearest(self) -> None:
        csv_text = (
            "QLD DESI 7-day storm tide operational data\n"
            "Site,DateTime,Water Level,Prediction,Residual,Latitude,Longitude\n"
            "Cairns,2026-04-14 10:00:00,1.50,1.40,0.10,-16.92,145.77\n"
            "Tangalooma,2026-04-14 10:00:00,1.40,1.35,0.05,-27.18,153.37\n"
            "Scarborough,2026-04-14 10:00:00,1.62,1.48,0.14,-27.1975,153.1078\n"
            # Later row with -99.000 sentinel for Water Level & Residual must NOT wipe
            # the measured water level reading!
            "Scarborough,2026-04-14 10:10:00,-99.000,1.55,-99.000,-27.1975,153.1078\n"
        )
        reading = parse_storm_tides_csv(csv_text, REDCLIFFE_LAT, REDCLIFFE_LON)
        assert reading is not None
        assert reading.site == "Scarborough"
        assert reading.water_level == 1.62
        assert reading.prediction == 1.48
        assert reading.residual == 0.14
        assert reading.datetime_str == "2026-04-14 10:00:00"

    def test_all_sentinels_returns_none(self) -> None:
        csv_text = (
            "Site,DateTime,Water Level,Prediction,Residual,Latitude,Longitude\n"
            "Scarborough,2026-04-14 10:00:00,-99.000,-99.000,"
            "-99.000,-27.1975,153.1078\n"
        )
        assert parse_storm_tides_csv(csv_text, REDCLIFFE_LAT, REDCLIFFE_LON) is None


class TestWaveBuoysCsvParser:
    """Tests for parse_wave_buoys_csv including -99.90 sentinel handling."""

    def test_skips_sentinel_and_picks_nearest_buoy(self) -> None:
        csv_text = (
            "Site,DateTime,Hs,Hmax,Tp,Tz,SST,Direction,Latitude,Longitude\n"
            "Gold Coast,2026-04-14 10:00:00,1.10,1.90,8.0,5.0,23.5,120,-28.0,153.45\n"
            "Brisbane Mk4,2026-04-14 10:00:00,1.50,2.40,9.2,5.8,"
            "24.1,105,-27.49,153.63\n"
            "North Moreton Bay,2026-04-14 10:00:00,0.85,1.42,6.5,4.2,"
            "24.3,110,-27.167,153.233\n"
            # Sentinel row with -99.90 for all metrics is skipped
            "North Moreton Bay,2026-04-14 10:30:00,-99.90,-99.90,"
            "-99.90,-99.90,-99.90,-99.90,-27.167,153.233\n"
        )
        reading = parse_wave_buoys_csv(csv_text, REDCLIFFE_LAT, REDCLIFFE_LON)
        assert reading is not None
        assert reading.site == "North Moreton Bay"
        assert reading.hs == 0.85
        assert reading.hmax == 1.42
        assert reading.sst == 24.3
        assert reading.direction == 110.0

    def test_all_sentinels_returns_none(self) -> None:
        csv_text = (
            "Site,DateTime,Hs,Hmax,Tp,Tz,SST,Direction,Latitude,Longitude\n"
            "Woorim,2026-04-14 10:00:00,-99.90,-99.90,-99.90,"
            "-99.90,-99.90,-99.90,-27.07,153.20\n"
        )
        assert parse_wave_buoys_csv(csv_text, REDCLIFFE_LAT, REDCLIFFE_LON) is None


class TestSeqwaterDamsHtmlParser:
    """Tests for parse_seqwater_dams_html."""

    def test_parses_target_dams_and_source_ids(self) -> None:
        html = """
        <ul class="dam-levels-list">
          <li>
            <a href="/dam-levels#source=101">
              <div class="dam-levels-list__name">North Pine Dam</div>
              <div class="dam-levels-list__current-percentage">86.4%</div>
            </a>
          </li>
          <li>
            <a href="/dam-levels#source=102">
              <div class="dam-levels-list__name">Sideling Creek Dam</div>
              <div class="dam-levels-list__current-percentage">92.1%</div>
            </a>
          </li>
          <li>
            <a href="/dam-levels#source=103">
              <div class="dam-levels-list__name">Wivenhoe Dam</div>
              <div class="dam-levels-list__current-percentage">74.8%</div>
            </a>
          </li>
          <li>
            <a href="/dam-levels#source=104">
              <div class="dam-levels-list__name">Somerset Dam</div>
              <div class="dam-levels-list__current-percentage">81.2%</div>
            </a>
          </li>
          <li>
            <a href="/dam-levels#source=999">
              <div class="dam-levels-list__name">Hinze Dam</div>
              <div class="dam-levels-list__current-percentage">99.0%</div>
            </a>
          </li>
        </ul>
        """
        dams = parse_seqwater_dams_html(html)
        assert set(dams.keys()) == {
            "north_pine",
            "sideling_creek",
            "wivenhoe",
            "somerset",
        }
        assert dams["north_pine"].percentage == 86.4
        assert dams["north_pine"].source_id == "101"
        assert dams["wivenhoe"].percentage == 74.8
        assert dams["somerset"].name == "Somerset Dam"

    def test_ignores_rows_without_source_id_and_secondary_source_links(self) -> None:
        html = """
        <ul class="dam-levels-list">
          <li>
            <a href="/dam-levels#source=127">Somerset</a>
            <a href="/dam-levels#source=490">Wivenhoe note</a>
            <div class="dam-levels-list__name">Somerset Dam</div>
            <div class="dam-levels-list__name">Wivenhoe Dam</div>
            <div class="dam-levels-list__current-percentage">79.9%</div>
            <div class="dam-levels-list__current-percentage">99.9%</div>
          </li>
          <li>
            <div class="dam-levels-list__name">Wivenhoe Dam</div>
            <div class="dam-levels-list__current-percentage">100.0%</div>
          </li>
        </ul>
        """
        dams = parse_seqwater_dams_html(html)
        assert list(dams.keys()) == ["somerset"]
        assert dams["somerset"].percentage == 79.9
        assert dams["somerset"].source_id == "127"

    def test_empty_html_returns_empty_dict(self) -> None:
        assert parse_seqwater_dams_html("<html><body>No dams</body></html>") == {}


class TestHolidayParsers:
    """Tests for parse_nager_holidays and parse_school_holidays_ics."""

    def test_parse_nager_holidays_filters_to_qld(self) -> None:
        payload = [
            {
                "date": "2026-05-04",
                "localName": "Labour Day",
                "name": "Labour Day",
                "global": False,
                "counties": ["AU-QLD", "AU-NT"],
            },
            {
                "date": "2026-03-09",
                "localName": "Labour Day (VIC)",
                "name": "Labour Day",
                "global": False,
                "counties": ["AU-VIC"],
            },
            {
                "date": "2026-01-01",
                "localName": "New Year's Day",
                "name": "New Year's Day",
                "global": True,
                "counties": None,
            },
            {
                "date": "not-a-date",
                "localName": "Broken",
                "global": True,
            },
        ]
        events = parse_nager_holidays(payload)
        assert [ev.name for ev in events] == ["New Year's Day", "Labour Day"]
        assert events[0].start_date == date(2026, 1, 1)
        assert events[0].end_date == date(2026, 1, 2)
        assert events[0].kind == "public"
        assert events[1].start_date == date(2026, 5, 4)

    def test_parse_school_holidays_ics_unfolds_and_parses(self) -> None:
        ics_text = (
            "BEGIN:VCALENDAR\r\n"
            "VERSION:2.0\r\n"
            "BEGIN:VEVENT\r\n"
            "SUMMARY:Winter School\r\n"
            "  Holidays\r\n"
            "DESCRIPTION:Term 2 break\\, Queensland\\nEnjoy!\r\n"
            "DTSTART;VALUE=DATE:20260627\r\n"
            "DTEND;VALUE=DATE:20260712\r\n"
            "END:VEVENT\r\n"
            "BEGIN:VEVENT\r\n"
            "SUMMARY:Autumn School Holidays\r\n"
            "DTSTART:20260403T000000Z\r\n"
            "END:VEVENT\r\n"
            "BEGIN:VEVENT\r\n"
            "SUMMARY:Australia Day Public Holiday\r\n"
            "DTSTART;VALUE=DATE:20260126\r\n"
            "END:VEVENT\r\n"
            "BEGIN:VEVENT\r\n"
            "SUMMARY:Staff Development Day/Student Free Day\r\n"
            "DTSTART;VALUE=DATE:20260122\r\n"
            "END:VEVENT\r\n"
            "BEGIN:VEVENT\r\n"
            "SUMMARY:Invalid Event\r\n"
            "DTSTART:BADDATE\r\n"
            "END:VEVENT\r\n"
            "END:VCALENDAR\r\n"
        )
        events = parse_school_holidays_ics(ics_text)
        assert len(events) == 2
        assert events[0].name == "Autumn School Holidays"
        assert events[0].start_date == date(2026, 4, 3)
        assert events[0].end_date == date(2026, 4, 4)
        assert events[0].kind == "school"

        assert events[1].name == "Winter School Holidays"
        assert events[1].start_date == date(2026, 6, 27)
        assert events[1].end_date == date(2026, 7, 12)
        assert events[1].description == "Term 2 break, Queensland Enjoy!"
