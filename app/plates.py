from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.screws.geometry import (
    append_disk,
    append_ring_band,
    append_wall_grid,
    station_vectors,
)
from app.stl import Facet, Point3D


@dataclass(frozen=True)
class CircleHole:
    radius: float


@dataclass(frozen=True)
class HexHole:
    width: float


@dataclass(frozen=True)
class RectHole:
    x0: float
    y0: float
    x1: float
    y1: float


Hole = CircleHole | HexHole | RectHole

WallBuilder = Callable[
    [list[Facet], Sequence[Point3D], Sequence[Point3D], tuple[float, float]], None
]


def _hex_radius(angle: float, width: float) -> float:
    step = math.pi / 6.0
    local = math.fmod(math.fmod(angle, 2.0 * step) + 2.0 * step, 2.0 * step) - step
    return (width / 2.0) / math.cos(local)


class PlateBuilder:
    def __init__(
        self,
        x_borders: Sequence[float],
        y_borders: Sequence[float],
        thickness: float,
        samples_per_edge: int,
    ) -> None:
        self.x_borders = list(x_borders)
        self.y_borders = list(y_borders)
        self.thickness = thickness
        self.samples = samples_per_edge
        self._edge_cache: dict[tuple, list[tuple[float, float]]] = {}
        self.facets: list[Facet] = []

    def _segment(self, p0: tuple[float, float], p1: tuple[float, float]) -> list[tuple[float, float]]:
        forward = (p0, p1) <= (p1, p0)
        key = (p0, p1) if forward else (p1, p0)
        cached = self._edge_cache.get(key)
        if cached is None:
            start, end = key
            cached = [
                (
                    start[0] * (1.0 - index / self.samples) + end[0] * (index / self.samples),
                    start[1] * (1.0 - index / self.samples) + end[1] * (index / self.samples),
                )
                for index in range(self.samples)
            ]
            self._edge_cache[key] = cached
        if forward:
            return list(cached)
        start, end = key
        reversed_points = cached[1:] + [end]
        return list(reversed(reversed_points))

    def _cell_outline(self, column: int, row: int) -> list[tuple[float, float]]:
        x0, x1 = self.x_borders[column], self.x_borders[column + 1]
        y0, y1 = self.y_borders[row], self.y_borders[row + 1]
        points: list[tuple[float, float]] = []
        points.extend(self._segment((x0, y0), (x1, y0)))
        points.extend(self._segment((x1, y0), (x1, y1)))
        points.extend(self._segment((x1, y1), (x0, y1)))
        points.extend(self._segment((x0, y1), (x0, y0)))
        return points

    @staticmethod
    def _rotate_to_angle_zero(
        points: list[tuple[float, float]], center: tuple[float, float]
    ) -> list[tuple[float, float]]:
        def angle(point: tuple[float, float]) -> float:
            value = math.atan2(point[1] - center[1], point[0] - center[0])
            return value if value >= 0.0 else value + 2.0 * math.pi

        pivot = min(range(len(points)), key=lambda index: angle(points[index]))
        return points[pivot:] + points[:pivot]

    def _hole_outline(
        self, hole: Hole, center: tuple[float, float], count: int
    ) -> list[tuple[float, float]]:
        cx, cy = center
        if isinstance(hole, CircleHole):
            return [
                (cx + hole.radius * cosine, cy + hole.radius * sine)
                for cosine, sine in station_vectors(count)
            ]
        if isinstance(hole, HexHole):
            return [
                (
                    cx + _hex_radius(2.0 * math.pi * index / count, hole.width) * cosine,
                    cy + _hex_radius(2.0 * math.pi * index / count, hole.width) * sine,
                )
                for index, (cosine, sine) in enumerate(station_vectors(count))
            ]
        points: list[tuple[float, float]] = []
        points.extend(self._segment((hole.x0, hole.y0), (hole.x1, hole.y0)))
        points.extend(self._segment((hole.x1, hole.y0), (hole.x1, hole.y1)))
        points.extend(self._segment((hole.x1, hole.y1), (hole.x0, hole.y1)))
        points.extend(self._segment((hole.x0, hole.y1), (hole.x0, hole.y0)))
        return self._rotate_to_angle_zero(points, center)

    @staticmethod
    def _lift(points: Sequence[tuple[float, float]], z_value: float) -> list[Point3D]:
        return [(x_value, y_value, z_value) for x_value, y_value in points]

    def add_cell(
        self,
        column: int,
        row: int,
        hole: Hole | None = None,
        center: tuple[float, float] | None = None,
        wall_builder: WallBuilder | None = None,
    ) -> None:
        x0, x1 = self.x_borders[column], self.x_borders[column + 1]
        y0, y1 = self.y_borders[row], self.y_borders[row + 1]
        cell_center = center or ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
        outline = self._cell_outline(column, row)
        if hole is None:
            top = self._lift(outline, self.thickness)
            bottom = self._lift(outline, 0.0)
            append_disk(
                self.facets, top, (cell_center[0], cell_center[1], self.thickness), facing_up=True
            )
            append_disk(self.facets, bottom, (cell_center[0], cell_center[1], 0.0), facing_up=False)
            return
        rotated = self._rotate_to_angle_zero(outline, cell_center)
        hole_outline = self._hole_outline(hole, cell_center, len(rotated))
        top_outer = self._lift(rotated, self.thickness)
        bottom_outer = self._lift(rotated, 0.0)
        top_hole = self._lift(hole_outline, self.thickness)
        bottom_hole = self._lift(hole_outline, 0.0)
        append_ring_band(self.facets, top_hole, top_outer, facing_up=True)
        append_ring_band(self.facets, bottom_hole, bottom_outer, facing_up=False)
        if wall_builder is not None:
            wall_builder(self.facets, top_hole, bottom_hole, cell_center)
        else:
            append_wall_grid(
                self.facets,
                [[bottom_hole[index], top_hole[index]] for index in range(len(top_hole))],
                reverse=True,
            )

    def add_outline_walls(self, outline: Sequence[tuple[float, float]] | None = None) -> None:
        if outline is None:
            points: list[tuple[float, float]] = []
            x_first, x_last = self.x_borders[0], self.x_borders[-1]
            y_first, y_last = self.y_borders[0], self.y_borders[-1]
            for column in range(len(self.x_borders) - 1):
                points.extend(
                    self._segment(
                        (self.x_borders[column], y_first), (self.x_borders[column + 1], y_first)
                    )
                )
            for row in range(len(self.y_borders) - 1):
                points.extend(
                    self._segment(
                        (x_last, self.y_borders[row]), (x_last, self.y_borders[row + 1])
                    )
                )
            for column in range(len(self.x_borders) - 1, 0, -1):
                points.extend(
                    self._segment(
                        (self.x_borders[column], y_last), (self.x_borders[column - 1], y_last)
                    )
                )
            for row in range(len(self.y_borders) - 1, 0, -1):
                points.extend(
                    self._segment(
                        (x_first, self.y_borders[row]), (x_first, self.y_borders[row - 1])
                    )
                )
            outline = points
        bottom = self._lift(outline, 0.0)
        top = self._lift(outline, self.thickness)
        append_wall_grid(
            self.facets, [[bottom[index], top[index]] for index in range(len(bottom))]
        )
