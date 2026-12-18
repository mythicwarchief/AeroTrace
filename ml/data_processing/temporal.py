"""UTC temporal window helpers.

Windows are half-open ``[start_time, end_time)``.  No helper fabricates
observations or fills missing timestamps.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from pydantic import model_validator

from .models import AeroTraceModel, UtcTimestamp, format_utc, utc_now


class TimeWindow(AeroTraceModel):
    start_time: UtcTimestamp
    end_time: UtcTimestamp

    @model_validator(mode="after")
    def _ordered(self) -> "TimeWindow":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self

    @property
    def duration_seconds(self) -> float:
        return (self.end_time - self.start_time).total_seconds()

    def contains(self, timestamp: datetime) -> bool:
        return self.start_time <= timestamp.astimezone(timezone.utc) < self.end_time

    def overlaps(self, other: "TimeWindow") -> bool:
        return self.start_time < other.end_time and other.start_time < self.end_time


def utc_time_window(start_time: datetime, end_time: datetime) -> TimeWindow:
    return TimeWindow(start_time=start_time, end_time=end_time)


def floor_to_hour(timestamp: datetime) -> datetime:
    return timestamp.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def ceil_to_hour(timestamp: datetime) -> datetime:
    floored = floor_to_hour(timestamp)
    if floored < timestamp.astimezone(timezone.utc):
        return floored + timedelta(hours=1)
    return floored


def iter_hours(start_time: datetime, end_time: datetime) -> list[datetime]:
    """Return UTC hour starts in ``[start_time, end_time)``.

    ``start_time`` is floored to the hour and ``end_time`` is exclusive.
    Callers must treat absent hours as missing rather than filled.
    """
    if end_time <= start_time:
        return []
    current = floor_to_hour(start_time)
    end = end_time.astimezone(timezone.utc)
    hours: list[datetime] = []
    while current < end:
        hours.append(current)
        current += timedelta(hours=1)
    return hours


def hour_label(timestamp: datetime) -> str:
    return format_utc(floor_to_hour(timestamp))


def date_range_inclusive(start_time: datetime, end_time: datetime) -> list[str]:
    """Return UTC calendar dates overlapping ``[start_time, end_time)``."""
    if end_time <= start_time:
        return []
    start = start_time.astimezone(timezone.utc)
    end = (end_time.astimezone(timezone.utc) - timedelta(microseconds=1))
    current = start.date()
    last = end.date()
    dates: list[str] = []
    while current <= last:
        dates.append(current.isoformat())
        current += timedelta(days=1)
    return dates


def generated_at() -> datetime:
    return utc_now()
