"""Coordinate handling, bounding boxes, grid cells and spatial alignment.

All coordinates use WGS84 latitude/longitude in decimal degrees.  Spatial
alignment helpers never interpolate environmental values; they only identify
the nearest grid point or test membership.
"""

from __future__ import annotations

import math
from typing import Iterable, Sequence

from pydantic import field_validator, model_validator

from .models import AeroTraceModel, Location

EARTH_RADIUS_KM = 6371.0088


class BoundingBox(AeroTraceModel):
    """WGS84 west/south/east/north bounding box."""

    west: float
    south: float
    east: float
    north: float

    @field_validator("west", "east")
    @classmethod
    def _valid_longitude(cls, value: float) -> float:
        if not -180.0 <= value <= 180.0:
            raise ValueError("longitude must be between -180 and 180")
        return float(value)

    @field_validator("south", "north")
    @classmethod
    def _valid_latitude(cls, value: float) -> float:
        if not -90.0 <= value <= 90.0:
            raise ValueError("latitude must be between -90 and 90")
        return float(value)

    @model_validator(mode="after")
    def _ordered(self) -> "BoundingBox":
        if self.west >= self.east:
            raise ValueError("west must be less than east")
        if self.south >= self.north:
            raise ValueError("south must be less than north")
        return self

    @classmethod
    def from_settings_tuple(cls, values: Sequence[float]) -> "BoundingBox":
        if len(values) != 4:
            raise ValueError("bounding box must contain west,south,east,north")
        return cls(west=values[0], south=values[1], east=values[2], north=values[3])

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.west, self.south, self.east, self.north)

    def as_cds_area(self) -> list[float]:
        """CDS area order is north, west, south, east."""
        return [self.north, self.west, self.south, self.east]

    def as_firms_area(self) -> str:
        """FIRMS area order is west,south,east,north."""
        return f"{self.west},{self.south},{self.east},{self.north}"

    def contains(self, latitude: float, longitude: float) -> bool:
        return self.west <= longitude <= self.east and self.south <= latitude <= self.north

    def center(self) -> Location:
        return Location(
            latitude=(self.south + self.north) / 2.0,
            longitude=(self.west + self.east) / 2.0,
        )


class SpatialGridCell(AeroTraceModel):
    """One grid cell of a regular latitude/longitude source grid."""

    grid_cell_id: str
    latitude: float
    longitude: float
    resolution_degrees: float

    def location(self) -> Location:
        return Location(latitude=self.latitude, longitude=self.longitude)


def make_grid_cell_id(latitude: float, longitude: float, resolution_degrees: float) -> str:
    """Deterministic identifier for a regular lat/lon grid cell."""
    label = f"{resolution_degrees:g}".replace(".", "p")
    return f"grid_{latitude:+09.4f}_{longitude:+010.4f}_r{label}"


def make_grid_cell(
    latitude: float, longitude: float, resolution_degrees: float
) -> SpatialGridCell:
    return SpatialGridCell(
        grid_cell_id=make_grid_cell_id(latitude, longitude, resolution_degrees),
        latitude=float(latitude),
        longitude=float(longitude),
        resolution_degrees=float(resolution_degrees),
    )


def haversine_distance_km(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    """Great-circle distance in kilometres using the haversine formula."""
    lat1 = math.radians(latitude_a)
    lat2 = math.radians(latitude_b)
    delta_lat = math.radians(latitude_b - latitude_a)
    delta_lon = math.radians(longitude_b - longitude_a)
    a = (
        math.sin(delta_lat / 2.0) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(1.0 - a, 0.0)))
    return EARTH_RADIUS_KM * c


def nearest_grid_cell(
    latitude: float,
    longitude: float,
    cells: Iterable[SpatialGridCell],
) -> SpatialGridCell | None:
    """Return the nearest grid cell without interpolation.

    Ties resolve deterministically by ``grid_cell_id``.  The nearest cell may
    be far from the requested point; callers must report the distance.
    """
    best: SpatialGridCell | None = None
    best_key: tuple[float, str] | None = None
    for cell in cells:
        distance = haversine_distance_km(latitude, longitude, cell.latitude, cell.longitude)
        key = (distance, cell.grid_cell_id)
        if best_key is None or key < best_key:
            best = cell
            best_key = key
    return best


def point_in_bbox(latitude: float, longitude: float, bbox: BoundingBox) -> bool:
    return bbox.contains(latitude, longitude)
