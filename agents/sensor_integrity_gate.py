"""Read-only assessment of canonical observations for one investigation scope."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from pydantic import Field, ValidationError

from .common import Contract, Count, Fraction, Observation, ObservationQuality, Text, TimeRange
from .workflow import SensorIntegrityResult


class GatePolicy(Contract):
    """Supply only reviewed requirements for the selected analysis."""

    minimum_completeness: Fraction | None = None
    expected_units: dict[Text, Text] = Field(default_factory=dict)


class _Scope(Contract):
    expected_records: Count | None
    window: TimeRange | None


def _slot(row: Observation) -> tuple:
    """Do not conflate different sources, locations or averaging periods."""
    site = row.station_id
    if site is None and row.location is not None:
        site = (row.location.latitude, row.location.longitude)
    return (row.source, site, row.variable, row.timestamp, row.timestamp_semantics,
            row.averaging_duration_seconds)


def _validation_reasons(error: ValidationError) -> set[str]:
    """Describe malformed inputs without echoing raw payloads."""
    reasons = set()
    for issue in error.errors(include_input=False, include_url=False):
        path = issue["loc"]
        field = str(path[0]) if path else "observation"
        if issue["type"] == "finite_number":
            reasons.add(f"Non-finite {field}")
        elif not path and issue["type"] == "value_error":
            reasons.add(issue["msg"].removeprefix("Value error, "))
        else:
            reasons.add(f"Missing or invalid {field}")
    return reasons


@dataclass(frozen=True)
class Assessment:
    """Internal snapshot. Exclusions refer to positions in the original batch."""

    report: SensorIntegrityResult
    eligible: tuple[Observation, ...]
    excluded: dict[int, str]


def assess_observations(
    observations: Iterable[Observation | dict[str, object]],
    *,
    expected_records: int | None = None,
    window: TimeRange | None = None,
    policy: GatePolicy | None = None,
) -> Assessment:
    """Assess a pre-scoped batch without repairing, imputing or converting it.

    The caller supplies the expected count from the source schedule. Neither
    row count nor averaging duration establishes the expected sampling cadence.
    """
    scope = _Scope(expected_records=expected_records, window=window)
    policy = policy or GatePolicy()
    flags: set[str] = set()
    issues: Counter[str] = Counter()
    groups: dict[tuple, list[int]] = defaultdict(list)
    parsed: dict[int, Observation] = {}
    excluded: dict[int, str] = {}
    identities: dict[str, set[tuple]] = defaultdict(set)

    for index, item in enumerate(observations):
        # Revalidate even previously parsed instances, which are mutable.
        raw = item.model_dump(warnings=False) if isinstance(item, Observation) else item
        try:
            row = Observation.model_validate(raw)
        except ValidationError as error:
            excluded[index] = "invalid_record"
            issues.update(_validation_reasons(error))
            # A malformed timestamp, for example, need not erase valid source flags.
            if isinstance(raw, dict) and "quality" in raw:
                try:
                    flags.update(ObservationQuality.model_validate(raw["quality"]).flags)
                except ValidationError:
                    issues["Unusable quality metadata"] += 1
            continue
        flags.update(row.quality.flags)
        if scope.window and not scope.window.start_time <= row.timestamp < scope.window.end_time:
            excluded[index] = "outside_window"
            issues["Outside requested time window"] += 1
            continue
        key = _slot(row)
        parsed[index] = row
        groups[key].append(index)
        identities[row.observation_id].add(key)

    conflicts = {key for keys in identities.values() if len(keys) > 1 for key in keys}
    candidates: dict[str, list[int]] = defaultdict(list)
    for key, indices in groups.items():
        rows = [parsed[i] for i in indices]
        if len(rows) > 1 or key in conflicts:
            flags.add("duplicate_record")
            issues["Duplicate observation"] += len(rows) - 1
        readings = {
            (r.value, r.unit, r.original_value, r.original_unit, r.quality.status,
             frozenset(r.quality.flags) - {"duplicate_record"})
            for r in rows
        }
        if key in conflicts or len(readings) != 1 or any(r.location != rows[0].location for r in rows):
            excluded.update(dict.fromkeys(indices, "conflict"))
            issues["Conflicting observations excluded"] += 1
            if len({(r.unit, r.original_unit) for r in rows}) > 1:
                flags.add("unit_inconsistent")
            continue
        # Stable representative even when equivalent copies have different IDs.
        selected = indices[0] if len(indices) == 1 else min(
            indices, key=lambda i: parsed[i].model_dump_json()
        )
        excluded.update({i: "duplicate" for i in indices if i != selected})
        row = parsed[selected]
        if row.quality.status != "valid":
            excluded[selected] = row.quality.status
            issues[f"Excluded quality status: {row.quality.status}"] += 1
            continue
        if set(row.quality.flags) - {"unit_converted", "duplicate_record"}:
            excluded[selected] = "quality_flags"
            issues["Quality flags require review"] += 1
            continue
        if any("duplicate_record" in r.quality.flags for r in rows):
            issues["Upstream duplicate flag"] += 1
        expected = policy.expected_units.get(row.variable)
        if (row.unit is None or (expected is not None and row.unit != expected)
                or (row.original_unit != row.unit and "unit_converted" not in row.quality.flags)):
            excluded[selected] = "unit_mismatch"
            flags.add("unit_inconsistent")
            issues["Unit does not match declared metadata"] += 1
            continue
        candidates[row.variable].append(selected)

    accepted: list[int] = []
    for indices in candidates.values():
        if len({parsed[i].unit for i in indices}) > 1:
            # Without a declared canonical unit there is no defensible winner.
            flags.add("unit_inconsistent")
            issues["Mixed canonical units for one variable"] += len(indices)
            excluded.update(dict.fromkeys(indices, "mixed_units"))
        else:
            accepted.extend(indices)

    usable = len(accepted)
    limitations = []
    total = scope.expected_records
    completeness = None
    blocked = usable == 0
    if not usable:
        limitations.append("No usable observations remain.")
    if total is None:
        limitations.append("Expected record count unknown; temporal completeness is unknown.")
    elif total == 0 or usable > total:
        blocked = True
        limitations.append("Expected count is zero or inconsistent with usable records.")
    else:
        completeness = usable / total
        if usable < total:
            limitations.append(f"Only {usable} of {total} expected records are usable.")
    minimum = policy.minimum_completeness
    if minimum is not None and (completeness is None or completeness < minimum):
        blocked = True
        limitations.append(f"Cannot establish the configured minimum completeness of {minimum}.")
    if issues:
        limitations.append("Use only eligible unique observations; review excluded or flagged records.")
    decision = "block" if blocked else "qualify" if limitations else "pass"
    reasons = [f"Usable unique observations: {usable}"]
    reasons.extend(f"{name}: {count}" for name, count in sorted(issues.items()) if count)
    report = SensorIntegrityResult(
        decision=decision, completeness=completeness, flags=sorted(flags),
        reasons=reasons, limitations=limitations,
    )
    if blocked:
        excluded.update(dict.fromkeys(accepted, "gate_blocked"))
        accepted.clear()
    eligible = sorted((parsed[i] for i in accepted), key=lambda r: (r.timestamp, r.observation_id))
    return Assessment(report, tuple(eligible), excluded)


def sensor_integrity_gate(
    observations: Iterable[Observation | dict[str, object]],
    *,
    expected_records: int | None = None,
    window: TimeRange | None = None,
    policy: GatePolicy | None = None,
) -> SensorIntegrityResult:
    """Public report for the same assessment used by analytical tools."""
    return assess_observations(
        observations, expected_records=expected_records, window=window, policy=policy
    ).report
