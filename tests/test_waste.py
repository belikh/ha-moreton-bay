"""Unit tests for pure waste, recycling, and organics schedule calculations."""

from __future__ import annotations

from datetime import date

import pytest

from custom_components.moreton_bay.waste import (
    BIN_GENERAL,
    BIN_ORGANICS,
    BIN_RECYCLING,
    EPOCH,
    bins_for_date,
    collection_type,
    is_organics_week,
    is_recycle_week,
    next_collection_date,
    next_organics_date,
    next_recycle_date,
    normalise_recycle_week,
    normalise_weekday,
    organics_out_tonight,
    put_bins_out_tonight,
    put_out_tonight,
    recycle_out_tonight,
    recycling_out_tonight,
    this_week_bins,
    upcoming_events,
)


class TestNormalisation:
    """Weekday and recycle week normalisation helpers."""

    def test_normalise_weekday(self) -> None:
        assert normalise_weekday("  tuesday ") == "TUESDAY"
        assert normalise_weekday("Friday") == "FRIDAY"
        assert normalise_weekday("INVALID") is None
        assert normalise_weekday("") is None
        assert normalise_weekday(None) is None

    def test_normalise_recycle_week(self) -> None:
        assert normalise_recycle_week("week 1") == "WEEK 1"
        assert normalise_recycle_week("  WEEK 2  ") == "WEEK 2"
        assert normalise_recycle_week("WEEK 3") is None
        assert normalise_recycle_week("") is None
        assert normalise_recycle_week(None) is None


class TestNextCollectionDate:
    """Tests for next_collection_date."""

    def test_upcoming_weekday(self) -> None:
        # 2026-01-05 is Monday; Tuesday is 2026-01-06.
        assert next_collection_date("TUESDAY", date(2026, 1, 5)) == date(2026, 1, 6)
        assert next_collection_date("sunday", date(2026, 1, 5)) == date(2026, 1, 11)

    def test_same_day_returns_today(self) -> None:
        assert next_collection_date("MONDAY", date(2026, 1, 5)) == date(2026, 1, 5)

    def test_wrap_around_next_week(self) -> None:
        # Wednesday -> next Monday is 5 days later.
        assert next_collection_date("MONDAY", date(2026, 1, 7)) == date(2026, 1, 12)

    def test_invalid_or_missing_day_returns_none(self) -> None:
        assert next_collection_date("FUNDAY", date(2026, 1, 5)) is None
        assert next_collection_date(None, date(2026, 1, 5)) is None
        assert next_collection_date("", date(2026, 1, 5)) is None


class TestRecycleAndOrganicsWeeks:
    """Tests for fortnightly WEEK 1 / WEEK 2 alternation."""

    def test_epoch_week_is_week_1(self) -> None:
        # EPOCH = Monday 2026-01-05 -> WEEK 1
        assert is_recycle_week("WEEK 1", EPOCH) is True
        assert is_recycle_week("WEEK 2", EPOCH) is False
        assert is_organics_week("WEEK 1", EPOCH) is False
        assert is_organics_week("WEEK 2", EPOCH) is True

        # Following week (2026-01-12) -> WEEK 2
        next_week = date(2026, 1, 12)
        assert is_recycle_week("WEEK 1", next_week) is False
        assert is_recycle_week("WEEK 2", next_week) is True
        assert is_organics_week("WEEK 1", next_week) is True
        assert is_organics_week("WEEK 2", next_week) is False

    def test_invalid_recycle_week_returns_false(self) -> None:
        assert is_recycle_week("WEEK 3", EPOCH) is False
        assert is_recycle_week(None, EPOCH) is False
        assert is_organics_week("WEEK 3", EPOCH) is False
        assert is_organics_week(None, EPOCH) is False

    def test_next_recycle_date_valid(self) -> None:
        # Monday 2026-01-05 is WEEK 1; Tuesday 2026-01-06 is WEEK 1.
        assert next_recycle_date("TUESDAY", "WEEK 1", date(2026, 1, 5)) == date(
            2026, 1, 6
        )
        # For WEEK 2 property, recycling is the following Tuesday (2026-01-13).
        assert next_recycle_date("TUESDAY", "WEEK 2", date(2026, 1, 5)) == date(
            2026, 1, 13
        )

    @pytest.mark.parametrize(
        ("bin_day", "recycle_week"),
        [
            ("TUESDAY", None),
            ("TUESDAY", ""),
            ("TUESDAY", "WEEK 99"),
            ("BOGUS", "WEEK 1"),
            (None, "WEEK 1"),
        ],
    )
    def test_next_recycle_date_invalid_returns_none(
        self, bin_day: str | None, recycle_week: str | None
    ) -> None:
        assert next_recycle_date(bin_day, recycle_week, date(2026, 1, 5)) is None

    def test_next_organics_date_valid_and_invalid(self) -> None:
        # WEEK 1 property: Tuesday 2026-01-06 is recycling, so organics is 2026-01-13.
        assert next_organics_date("TUESDAY", "WEEK 1", date(2026, 1, 5)) == date(
            2026, 1, 13
        )
        # WEEK 2 property: Tuesday 2026-01-06 is organics.
        assert next_organics_date("TUESDAY", "WEEK 2", date(2026, 1, 5)) == date(
            2026, 1, 6
        )
        assert next_organics_date("TUESDAY", "INVALID", date(2026, 1, 5)) is None
        assert next_organics_date("INVALID", "WEEK 1", date(2026, 1, 5)) is None


class TestThisWeekBinsAndTonightsBins:
    """Tests for this_week_bins, bins_for_date, and *_out_tonight helpers."""

    def test_this_week_bins_alternates(self) -> None:
        assert this_week_bins("TUESDAY", "WEEK 1", date(2026, 1, 5)) == (
            BIN_GENERAL,
            BIN_RECYCLING,
        )
        assert this_week_bins("TUESDAY", "WEEK 2", date(2026, 1, 5)) == (
            BIN_GENERAL,
            BIN_ORGANICS,
        )
        assert this_week_bins("TUESDAY", None, date(2026, 1, 5)) == (BIN_GENERAL,)
        assert this_week_bins("BOGUS", "WEEK 1", date(2026, 1, 5)) == ()

    def test_bins_for_date_non_collection_day_empty(self) -> None:
        assert bins_for_date("TUESDAY", "WEEK 1", date(2026, 1, 5)) == ()
        assert bins_for_date("TUESDAY", "WEEK 1", date(2026, 1, 6)) == (
            BIN_GENERAL,
            BIN_RECYCLING,
        )

    def test_collection_type(self) -> None:
        assert collection_type("TUESDAY", "WEEK 1", date(2026, 1, 5)) == "Recycling"
        assert (
            collection_type("TUESDAY", "WEEK 2", date(2026, 1, 5)) == "Garden Organics"
        )
        assert (
            collection_type("TUESDAY", None, date(2026, 1, 5)) == "General Waste only"
        )
        assert collection_type("BOGUS", "WEEK 1", date(2026, 1, 5)) == "Unknown"

    def test_put_bins_out_tonight(self) -> None:
        # Monday night before Tuesday collection -> True
        assert put_bins_out_tonight("TUESDAY", date(2026, 1, 5)) is True
        assert put_out_tonight("TUESDAY", date(2026, 1, 5)) is True
        # Tuesday itself -> False
        assert put_bins_out_tonight("TUESDAY", date(2026, 1, 6)) is False
        # Invalid day -> False
        assert put_bins_out_tonight("BOGUS", date(2026, 1, 5)) is False

    def test_recycling_and_organics_out_tonight(self) -> None:
        # Monday 2026-01-05 (WEEK 1): tomorrow is Tuesday 2026-01-06 (WEEK 1)
        assert recycling_out_tonight("TUESDAY", "WEEK 1", date(2026, 1, 5)) is True
        assert recycle_out_tonight("TUESDAY", "WEEK 1", date(2026, 1, 5)) is True
        assert organics_out_tonight("TUESDAY", "WEEK 1", date(2026, 1, 5)) is False

        # Next Monday 2026-01-12 (WEEK 2): tomorrow is Tuesday 2026-01-13 (WEEK 2)
        assert recycling_out_tonight("TUESDAY", "WEEK 1", date(2026, 1, 12)) is False
        assert organics_out_tonight("TUESDAY", "WEEK 1", date(2026, 1, 12)) is True

        # Non-eve night -> both False
        assert recycling_out_tonight("TUESDAY", "WEEK 1", date(2026, 1, 6)) is False
        assert organics_out_tonight("TUESDAY", "WEEK 1", date(2026, 1, 6)) is False

        # Invalid recycle_week -> both False
        assert recycling_out_tonight("TUESDAY", "BAD", date(2026, 1, 5)) is False
        assert organics_out_tonight("TUESDAY", "BAD", date(2026, 1, 5)) is False


class TestUpcomingEvents:
    """Tests for upcoming_events calendar generator."""

    def test_generates_alternating_weekly_events(self) -> None:
        events = upcoming_events(
            "TUESDAY",
            "WEEK 1",
            start=date(2026, 1, 5),
            end=date(2026, 1, 25),
        )
        assert len(events) == 3
        assert [ev.start_date for ev in events] == [
            date(2026, 1, 6),
            date(2026, 1, 13),
            date(2026, 1, 20),
        ]
        assert events[0].end_date == date(2026, 1, 7)
        assert events[0].bins == (BIN_GENERAL, BIN_RECYCLING)
        assert events[0].summary == "General Waste & Recycling"
        assert events[1].bins == (BIN_GENERAL, BIN_ORGANICS)
        assert events[1].summary == "General Waste & Garden Organics"
        assert events[2].bins == (BIN_GENERAL, BIN_RECYCLING)

    def test_empty_when_end_before_start_or_invalid_day(self) -> None:
        assert (
            upcoming_events("TUESDAY", "WEEK 1", date(2026, 1, 10), date(2026, 1, 5))
            == []
        )
        assert (
            upcoming_events("BOGUS", "WEEK 1", date(2026, 1, 5), date(2026, 1, 20))
            == []
        )
