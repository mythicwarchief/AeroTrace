"""Numerical kernels on compatible, finite, equally weighted samples."""

import math
from statistics import mean


def scalar(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    middle = len(values) // 2
    # Avoid overflow from adding two large middle values before dividing.
    median = mean(ordered[(len(values) - 1) // 2:middle + 1])
    return {
        "minimum": ordered[0], "maximum": ordered[-1],
        "sample_mean": mean(values), "median": median,
    }


def circular(degrees: list[float]) -> tuple[float | None, float]:
    """Equal-weight wind-from angles clockwise from north, in degrees."""
    angles = [math.radians(d % 360) for d in degrees]
    east = math.fsum(map(math.sin, angles)) / len(angles)
    north = math.fsum(map(math.cos, angles)) / len(angles)
    length = min(1.0, math.hypot(east, north))
    # Unit-vector cancellation within floating point roundoff, not a calm cutoff.
    if length <= 8 * math.ulp(1.0):
        return None, length
    bearing = math.degrees(math.atan2(east, north)) % 360
    return (0.0 if bearing == 360 else bearing), length


def change(before: float, after: float, *, angular: bool) -> tuple[dict[str, float], list[str]]:
    delta = after - before
    if angular:
        arc = (delta + 180) % 360 - 180
        return {"absolute_change": abs(arc)}, []
    if not math.isfinite(delta):
        return {}, ["Change exceeds finite numeric range."]
    result = {"change": delta, "absolute_change": abs(delta)}
    if before == 0:
        return result, ["Percentage change undefined for a zero baseline."]
    percent = (delta / before) * 100
    if not math.isfinite(percent):
        return result, ["Percentage change exceeds finite numeric range."]
    result["percentage_change"] = percent
    return result, []
