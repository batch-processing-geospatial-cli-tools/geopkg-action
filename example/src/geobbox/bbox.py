"""Compute the bounding box of any GeoJSON geometry."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any


class GeometryError(ValueError):
    """The input was not a GeoJSON geometry this tool understands."""


@dataclass(frozen=True, slots=True)
class BBox:
    """An axis-aligned bounding box in the geometry's own coordinate system."""

    min_x: float
    min_y: float
    max_x: float
    max_y: float

    def as_tuple(self) -> tuple[float, float, float, float]:
        """Return the box in the conventional (minx, miny, maxx, maxy) order."""
        return (self.min_x, self.min_y, self.max_x, self.max_y)


def _positions(node: Any) -> Iterator[tuple[float, float]]:
    """Yield every coordinate pair in an arbitrarily nested coordinate array."""
    if (
        isinstance(node, list)
        and len(node) >= 2
        and all(isinstance(value, (int, float)) for value in node[:2])
    ):
        yield float(node[0]), float(node[1])
        return
    if isinstance(node, list):
        for child in node:
            yield from _positions(child)
        return
    raise GeometryError(f"unexpected coordinate node: {node!r}")


def bbox_of(geometry: dict[str, Any]) -> BBox:
    """Return the bounding box of a GeoJSON geometry or GeometryCollection."""
    if not isinstance(geometry, dict) or "type" not in geometry:
        raise GeometryError("input is not a GeoJSON geometry object")

    if geometry["type"] == "GeometryCollection":
        members = geometry.get("geometries")
        if not isinstance(members, list) or not members:
            raise GeometryError("GeometryCollection has no geometries")
        boxes = [bbox_of(member) for member in members]
        return BBox(
            min(box.min_x for box in boxes),
            min(box.min_y for box in boxes),
            max(box.max_x for box in boxes),
            max(box.max_y for box in boxes),
        )

    if "coordinates" not in geometry:
        raise GeometryError(f"{geometry['type']} geometry has no coordinates")

    points = list(_positions(geometry["coordinates"]))
    if not points:
        raise GeometryError("geometry has no coordinates")
    xs = [x for x, _ in points]
    ys = [y for _, y in points]
    return BBox(min(xs), min(ys), max(xs), max(ys))
