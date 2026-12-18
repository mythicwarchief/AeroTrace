"""Coverage and freshness computation for stored observations.

Completeness is only reported when the expected record count can be derived
from a documented averaging duration. Otherwise it is ``null`` rather than
estimated.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Iterable, Sequence

from .models import (
    CoverageGap,
    DataCoverage,
    DataFreshness,
    Observation,
    VariableCoverage,
    utc_now,
)

DEFAULT_MAX_SLOTS = 50_000


def _usable(observation: Observation) -> bool:
    return observation.quality.status == "valid"


def _modal_duration(observations: Sequence[Observation]) -> int | None:
    durations = [
        observation.averaging_duration_seconds
        for observation in observations
        if observation.averaging_duration_seconds
    ]
    if not durations:
        return None
    duration, _count = Counter(durations).most_common(1)[0]
    return int(duration)


def _group_missing_slots(
    missing_slots: Sequence[int],
    slot_records: dict[int, list[Observation]],
) -> list[tuple[int, int, str]]:
    """Group contiguous missing slot indexes into ``(start, end, reason)`` runs."""
    groups: list[tuple[int, int, str]] = []
    for index in missing_slots:
        reason = "quality_rejected" if slot_records.get(index) else "source_missing"
        if groups and groups[-1][1] == index - 1 and groups[-1][2] == reason:
            start, _end, _reason = groups[-1]
            groups[-1] = (start, index, reason)
        else:
            groups.append((index, index, reason))
    return groups


def compute_coverage(
    *,
    observations: Iterable[Observation],
    start: datetime,
    end: datetime,
    pollutant: str | None = None,
    available_start: datetime | None = None,
    available_end: datetime | None = None,
    max_slots: int = DEFAULT_MAX_SLOTS,
) -> DataCoverage:
    """Compute coverage metadata for a requested window."""
    start = start.astimezone(timezone.utc)
    end = end.astimezone(timezone.utc)
    window = [
        observation
        for observation in observations
        if start <= observation.timestamp < end
    ]
    if pollutant:
        target = pollutant.strip().lower()
        window = [
            observation
            for observation in window
            if observation.variable.lower() == target
        ]

    variables_present = {observation.variable for observation in window}
    if pollutant:
        variables_present.add(pollutant)

    variables: dict[str, VariableCoverage] = {}
    gaps: list[CoverageGap] = []
    expected_total: int | None = 0
    observed_total = 0

    for variable in sorted(variables_present):
        variable_observations = [
            observation for observation in window if observation.variable == variable
        ]
        usable_observations = [observation for observation in variable_observations if _usable(observation)]
        duration = _modal_duration(variable_observations)

        if duration is None:
            observed = len({observation.timestamp for observation in usable_observations})
            variables[variable] = VariableCoverage(
                expected_records=None,
                observed_records=observed,
                missing_records=None,
                completeness=None,
            )
            expected_total = None
            observed_total += observed
            continue

        slot_count = int((end - start).total_seconds() // duration)
        if slot_count <= 0:
            variables[variable] = VariableCoverage(
                expected_records=0,
                observed_records=0,
                missing_records=0,
                completeness=None,
            )
            expected_total = None if expected_total is None else expected_total + 0
            continue

        slot_records: dict[int, list[Observation]] = {}
        for observation in variable_observations:
            index = int((observation.timestamp - start).total_seconds() // duration)
            if 0 <= index < slot_count:
                slot_records.setdefault(index, []).append(observation)

        usable_slots = {
            index
            for index, records in slot_records.items()
            if any(_usable(record) for record in records)
        }
        observed = len(usable_slots)

        if slot_count <= max_slots:
            missing_slots = [index for index in range(slot_count) if index not in usable_slots]
            for group_start, group_end, reason in _group_missing_slots(missing_slots, slot_records):
                gaps.append(
                    CoverageGap(
                        start_time=start + timedelta(seconds=group_start * duration),
                        end_time=start + timedelta(seconds=(group_end + 1) * duration),
                        missing_records=group_end - group_start + 1,
                        reason=reason,
                    )
                )

        completeness = min(observed / slot_count, 1.0)
        variables[variable] = VariableCoverage(
            expected_records=slot_count,
            observed_records=observed,
            missing_records=max(slot_count - observed, 0),
            completeness=completeness,
        )
        observed_total += observed
        if expected_total is not None:
            expected_total += slot_count

    if not variables:
        expected_total = None

    overall_completeness: float | None = None
    if expected_total:
        overall_completeness = min(observed_total / expected_total, 1.0)

    timestamps = [observation.timestamp for observation in window]
    return DataCoverage(
        requested_start=start,
        requested_end=end,
        available_start=available_start if available_start is not None else (min(timestamps) if timestamps else None),
        available_end=available_end if available_end is not None else (max(timestamps) if timestamps else None),
        expected_records=expected_total,
        observed_records=observed_total,
        missing_records=(
            max(expected_total - observed_total, 0) if expected_total is not None else None
        ),
        completeness=overall_completeness,
        gaps=gaps,
        variables=variables,
    )


def summarise_station_coverage(
    observations: Sequence[Observation],
    *,
    available_start: datetime | None = None,
    available_end: datetime | None = None,
) -> DataCoverage:
    """Return a windowless availability summary for a station."""
    timestamps = [observation.timestamp for observation in observations]
    usable = sum(1 for observation in observations if _usable(observation))
    return DataCoverage(
        requested_start=None,
        requested_end=None,
        available_start=available_start if available_start is not None else (min(timestamps) if timestamps else None),
        available_end=available_end if available_end is not None else (max(timestamps) if timestamps else None),
        expected_records=None,
        observed_records=usable,
        missing_records=None,
        completeness=None,
        gaps=[],
        variables={},
    )


def compute_freshness(
    *,
    observations: Sequence[Observation],
    last_ingested_at: datetime | None,
    tolerance_seconds: int | None,
    now: datetime | None = None,
    last_verified_at: datetime | None = None,
) -> DataFreshness:
    """Compute freshness metadata without inventing tolerances.

    When no tolerance is configured the status is ``unknown`` rather than
    guessing whether data is fresh or stale.
    """
    current = now or utc_now()
    latest = max((observation.timestamp for observation in observations), default=None)
    staleness_seconds: int | None = None
    notes: list[str] = []

    if latest is not None:
        staleness_seconds = max(int((current - latest).total_seconds()), 0)

    if latest is None:
        status = "unknown"
        notes.append("No observations are stored for this station.")
    elif tolerance_seconds is None:
        status = "unknown"
        notes.append("Freshness tolerance is not configured; freshness status is unknown.")
    elif staleness_seconds is not None and staleness_seconds <= tolerance_seconds:
        status = "fresh"
    else:
        status = "stale"
        notes.append("Source observations are older than the configured freshness tolerance.")

    return DataFreshness(
        source_latest_observation_at=latest,
        last_ingested_at=last_ingested_at,
        last_verified_at=last_verified_at,
        freshness_status=status,
        staleness_seconds=staleness_seconds,
        notes=notes,
    )
