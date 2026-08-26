from __future__ import annotations

import math
from dataclasses import dataclass

from app.stl import Edge, Point2D, Triangle


PI = math.pi


def involute(angle: float) -> float:
    return math.tan(angle) - angle


@dataclass
class ExternalSection:
    vertices: dict[int, Point2D]
    triangles: list[Triangle]
    outer_boundary: list[Edge]
    root_loop: list[int]
    polygon: list[int]
    root_left: list[int]
    root_right: list[int]
    gap_points: list[list[int]]


class ExternalSectionBuilder:
    def __init__(
        self,
        modulo: float,
        pressure_angle_degrees: float,
        teeth: int,
        profile_shift: float,
        *,
        transverse_modulo: float | None = None,
        transverse_pressure_angle_degrees: float | None = None,
    ) -> None:
        self.modulo = modulo
        effective_pressure_angle = (
            pressure_angle_degrees
            if transverse_pressure_angle_degrees is None
            else transverse_pressure_angle_degrees
        )
        self.pressure_angle = math.radians(effective_pressure_angle)
        self.teeth = teeth
        self.profile_shift = profile_shift
        self.transverse_modulo = (
            modulo if transverse_modulo is None else transverse_modulo
        )
        self.pitch_radius = self.transverse_modulo * teeth / 2.0
        self.tip_radius = (
            self.pitch_radius + modulo + profile_shift * modulo
        )
        self.root_radius = (
            self.pitch_radius - 1.25 * modulo + profile_shift * modulo
        )
        self.base_radius = self.pitch_radius * math.cos(self.pressure_angle)
        self.polygon_radius = self.root_radius - 0.5
        self.pitch = 2 * PI / teeth

        self._vertex_indexes: dict[Point2D, int] = {}

    def half_tooth(self, radius: float) -> float:
        shifted_half_width = (
            PI / (2 * self.teeth)
            + 2
            * self.profile_shift
            * math.tan(self.pressure_angle)
            / self.teeth
        )
        if radius <= self.base_radius:
            return shifted_half_width + involute(self.pressure_angle)
        radius_angle = math.acos(min(self.base_radius / radius, 1.0))
        return (
            shifted_half_width
            + involute(self.pressure_angle)
            - involute(radius_angle)
        )

    def ring_radius(self, index: int) -> float:
        return math.sqrt(
            self.base_radius**2
            + index * (self.tip_radius**2 - self.base_radius**2) / 9.0
        )

    def vertex(self, x_value: float, y_value: float) -> int:
        key = (round(x_value, 6), round(y_value, 6))
        if key not in self._vertex_indexes:
            self._vertex_indexes[key] = len(self._vertex_indexes)
        return self._vertex_indexes[key]

    def polar_vertex(self, radius: float, angle: float) -> int:
        return self.vertex(radius * math.cos(angle), radius * math.sin(angle))

    def coordinates(self, vertex: int) -> Point2D:
        return next(
            coordinates
            for coordinates, index in self._vertex_indexes.items()
            if index == vertex
        )

    def build(self) -> ExternalSection:
        teeth = self.teeth
        base_half_width = self.half_tooth(self.base_radius)
        tip_half_width = self.half_tooth(self.tip_radius)
        gap_width = self.pitch - 2 * base_half_width

        polygon: list[int] = []
        root_left: list[int] = []
        root_right: list[int] = []
        base_left: list[int] = []
        base_right: list[int] = []
        ring_left: list[list[int]] = [[] for _ in range(8)]
        ring_right: list[list[int]] = [[] for _ in range(8)]
        tip_points: list[list[int]] = []
        gap_points: list[list[int]] = []

        for tooth in range(teeth):
            center = (tooth + 1) * self.pitch
            polygon.append(self.polar_vertex(self.polygon_radius, center))
            left_angle = center - base_half_width
            right_angle = center + base_half_width
            root_left.append(self.polar_vertex(self.root_radius, left_angle))
            root_right.append(self.polar_vertex(self.root_radius, right_angle))
            base_left.append(self.polar_vertex(self.base_radius, left_angle))
            base_right.append(self.polar_vertex(self.base_radius, right_angle))

            for index in range(1, 9):
                radius = self.ring_radius(index)
                width = self.half_tooth(radius)
                ring_left[index - 1].append(
                    self.polar_vertex(radius, center - width)
                )
                ring_right[index - 1].append(
                    self.polar_vertex(radius, center + width)
                )

            tooth_tip: list[int] = []
            for index in range(10):
                offset = (2 * (index % 5) + 1) * tip_half_width / 9.0
                sign = -1 if index < 5 else 1
                tooth_tip.append(
                    self.polar_vertex(self.tip_radius, center + sign * offset)
                )
            tip_points.append(tooth_tip)

            gap: list[int] = []
            for index in range(10):
                angle = right_angle + index * gap_width / 9.0
                gap.append(self.polar_vertex(self.root_radius, angle))
            gap_points.append(gap)

        triangles: list[Triangle] = []
        for tooth in range(teeth):
            for index in range(8):
                if index == 0:
                    inner_left = base_left[tooth]
                    inner_right = base_right[tooth]
                else:
                    inner_left = ring_left[index - 1][tooth]
                    inner_right = ring_right[index - 1][tooth]
                outer_left = ring_left[index][tooth]
                outer_right = ring_right[index][tooth]
                triangles.append((inner_left, inner_right, outer_left))
                triangles.append((inner_right, outer_right, outer_left))

        for tooth in range(teeth):
            left = ring_left[7][tooth]
            right = ring_right[7][tooth]
            tooth_tip = tip_points[tooth]
            triangles.append((left, right, tooth_tip[0]))
            triangles.append((right, tooth_tip[9], tooth_tip[0]))
            for index in range(1, 9):
                triangles.append(
                    (tooth_tip[index], tooth_tip[index - 1], tooth_tip[9])
                )

        for tooth in range(teeth):
            triangles.append(
                (root_right[tooth], base_right[tooth], root_left[tooth])
            )
            triangles.append(
                (base_left[tooth], root_left[tooth], base_right[tooth])
            )

        outer_loop: list[int] = []
        for tooth in range(teeth):
            outer_loop.extend((root_left[tooth], base_left[tooth]))
            outer_loop.extend(ring_left[index][tooth] for index in range(8))
            outer_loop.extend(tip_points[tooth])
            outer_loop.extend(
                ring_right[index][tooth] for index in range(7, -1, -1)
            )
            outer_loop.extend((base_right[tooth], root_right[tooth]))
            outer_loop.extend(gap_points[tooth][1:])

        outer_boundary = []
        for index, first in enumerate(outer_loop):
            second = outer_loop[(index + 1) % len(outer_loop)]
            if first != second:
                outer_boundary.append((first, second))

        root_loop: list[int] = []
        for tooth in range(teeth):
            root_loop.extend((root_left[tooth], root_right[tooth]))
            root_loop.extend(gap_points[tooth][1:9])

        coordinates = {
            index: coordinates for coordinates, index in self._vertex_indexes.items()
        }
        return ExternalSection(
            vertices=coordinates,
            triangles=triangles,
            outer_boundary=outer_boundary,
            root_loop=root_loop,
            polygon=polygon,
            root_left=root_left,
            root_right=root_right,
            gap_points=gap_points,
        )


def orient_bottom_clockwise(
    vertices: dict[int, Point2D], triangles: list[Triangle]
) -> None:
    for index, triangle in enumerate(triangles):
        first, second, third = (vertices[vertex] for vertex in triangle)
        signed_area = (
            (second[0] - first[0]) * (third[1] - first[1])
            - (second[1] - first[1]) * (third[0] - first[0])
        )
        if signed_area > 0:
            triangles[index] = (triangle[0], triangle[2], triangle[1])
