"""Calendar entities for City of Moreton Bay waste and QLD holidays."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import MoretonBayConfigEntry, waste
from .const import DEVICE_HOLIDAYS, DEVICE_WASTE
from .coordinator import CommunityCoordinator
from .entity import MoretonBayEntity
from .models import HolidayEvent

_WASTE_LOOKAHEAD_DAYS = 30
_DEVICE_WASTE_NAME = "Moreton Bay Waste"
_DEVICE_HOLIDAYS_NAME = "Moreton Bay Holidays"


def _exclusive_end_date(start: date, end: date) -> date:
    """Return an exclusive end date strictly after *start* for HA all-day events."""
    if end > start:
        return end
    return start + timedelta(days=1)


def _holiday_to_calendar_event(holiday: HolidayEvent) -> CalendarEvent:
    """Convert a :class:`HolidayEvent` into a Home Assistant :class:`CalendarEvent`."""
    end = _exclusive_end_date(holiday.start_date, holiday.end_date)
    description = holiday.description.strip()
    if not description and holiday.kind:
        description = f"Queensland {holiday.kind} holiday"
    return CalendarEvent(
        start=holiday.start_date,
        end=end,
        summary=holiday.name,
        description=description or None,
    )


class MoretonBayWasteCalendar(MoretonBayEntity[CommunityCoordinator], CalendarEntity):
    """Calendar of kerbside general waste, recycling, and garden organics pickups."""

    _attr_has_entity_name = True
    _attr_translation_key = "waste_calendar"
    _attr_icon = "mdi:trash-can-outline"

    def __init__(self, coordinator: CommunityCoordinator, entry_id: str) -> None:
        """Initialise the waste collection calendar entity."""
        super().__init__(
            coordinator=coordinator,
            entry_id=entry_id,
            group_key=DEVICE_WASTE,
            device_name=_DEVICE_WASTE_NAME,
            unique_suffix="waste_calendar",
        )

    def _build_events(self, start: date, end: date) -> list[CalendarEvent]:
        """Build all-day waste collection events between *start* and *end* inclusive."""
        data = self.coordinator.data
        if data is None or data.waste is None or not data.waste.bin_day:
            return []

        raw_events = waste.upcoming_events(
            data.waste.bin_day,
            data.waste.recycle_week,
            start,
            end,
        )
        return [
            CalendarEvent(
                start=ev.start_date,
                end=_exclusive_end_date(ev.start_date, ev.end_date),
                summary=ev.summary,
                description=ev.description,
            )
            for ev in raw_events
        ]

    @property
    def event(self) -> CalendarEvent | None:
        """Return today's or the next upcoming waste collection event."""
        today = dt_util.now().date()
        events = self._build_events(
            today, today + timedelta(days=_WASTE_LOOKAHEAD_DAYS)
        )
        return events[0] if events else None

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return all waste collection events within the requested date range."""
        return self._build_events(
            dt_util.as_local(start_date).date(),
            dt_util.as_local(end_date).date(),
        )


class MoretonBayHolidaysCalendar(
    MoretonBayEntity[CommunityCoordinator], CalendarEntity
):
    """Calendar of Queensland public holidays and state school holiday periods."""

    _attr_has_entity_name = True
    _attr_translation_key = "holidays_calendar"
    _attr_icon = "mdi:calendar-star"

    def __init__(self, coordinator: CommunityCoordinator, entry_id: str) -> None:
        """Initialise the Queensland holidays calendar entity."""
        super().__init__(
            coordinator=coordinator,
            entry_id=entry_id,
            group_key=DEVICE_HOLIDAYS,
            device_name=_DEVICE_HOLIDAYS_NAME,
            unique_suffix="holidays_calendar",
        )

    def _sorted_holidays(self) -> list[HolidayEvent]:
        """Return all public and school holidays sorted by start date."""
        data = self.coordinator.data
        if data is None:
            return []
        combined = [*data.public_holidays, *data.school_holidays]
        combined.sort(key=lambda ev: (ev.start_date, ev.end_date, ev.name))
        return combined

    @property
    def event(self) -> CalendarEvent | None:
        """Return the currently active or next upcoming Queensland holiday event."""
        today = dt_util.now().date()
        for holiday in self._sorted_holidays():
            end = _exclusive_end_date(holiday.start_date, holiday.end_date)
            if end > today:
                return _holiday_to_calendar_event(holiday)
        return None

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return all holiday events overlapping the requested date range."""
        window_start = dt_util.as_local(start_date).date()
        window_end = dt_util.as_local(end_date).date()
        if window_end < window_start:
            return []

        events: list[CalendarEvent] = []
        for holiday in self._sorted_holidays():
            end = _exclusive_end_date(holiday.start_date, holiday.end_date)
            if end > window_start and holiday.start_date <= window_end:
                events.append(_holiday_to_calendar_event(holiday))
        return events


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MoretonBayConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up City of Moreton Bay calendar entities from a config entry."""
    coordinator = entry.runtime_data.community
    async_add_entities(
        [
            MoretonBayWasteCalendar(coordinator, entry.entry_id),
            MoretonBayHolidaysCalendar(coordinator, entry.entry_id),
        ]
    )
