from __future__ import annotations

import math
from collections.abc import Sequence

from app.gears.section import ExternalSection, ExternalSectionBuilder
from app.stl import Edge, Triangle


def _add_hollow_core(section: ExternalSection, builder: ExternalSectionBuilder) -> None:
    for gap_index in range(builder.teeth):
        gap = section.gap_points[gap_index]
        polygon_vertex = section.polygon[gap_index]
        next_polygon_vertex = section.polygon[(gap_index + 1) % builder.teeth]
        for index in range(9):
            section.triangles.append((gap[index], gap[index + 1], polygon_vertex))
        section.triangles.append(
            (polygon_vertex, next_polygon_vertex, gap[9])
        )

    for tooth in range(builder.teeth):
        section.triangles.append(
            (
                section.root_right[tooth],
                section.root_left[tooth],
                section.polygon[tooth],
            )
        )


def _angle(point: tuple[float, float]) -> float:
    result = math.atan2(point[1], point[0])
    return result if result >= 0 else result + 2 * math.pi


def _sorted_loop(section: ExternalSection, vertices: Sequence[int]) -> list[int]:
    return sorted(vertices, key=lambda vertex: _angle(section.vertices[vertex]))


def _triangulate_annulus(
    section: ExternalSection,
    inner_loop: Sequence[int],
    outer_loop: Sequence[int],
) -> None:
    inner = _sorted_loop(section, inner_loop)
    outer = _sorted_loop(section, outer_loop)
    inner_angles = [_angle(section.vertices[vertex]) for vertex in inner]
    outer_angles = [_angle(section.vertices[vertex]) for vertex in outer]
    inner_angles.append(inner_angles[0] + 2 * math.pi)
    outer_angles.append(outer_angles[0] + 2 * math.pi)

    inner_index = 0
    outer_index = 0
    inner_steps = 0
    outer_steps = 0
    while inner_steps < len(inner) or outer_steps < len(outer):
        next_inner_angle = (
            inner_angles[inner_index + 1]
            if inner_steps < len(inner)
            else math.inf
        )
        next_outer_angle = (
            outer_angles[outer_index + 1]
            if outer_steps < len(outer)
            else math.inf
        )
        if next_outer_angle <= next_inner_angle:
            next_outer_index = (outer_index + 1) % len(outer)
            section.triangles.append(
                (inner[inner_index], outer[outer_index], outer[next_outer_index])
            )
            outer_index = next_outer_index
            outer_steps += 1
        else:
            next_inner_index = (inner_index + 1) % len(inner)
            section.triangles.append(
                (inner[inner_index], inner[next_inner_index], outer[outer_index])
            )
            inner_index = next_inner_index
            inner_steps += 1


def _inner_boundary(loop: Sequence[int]) -> list[Edge]:
    return [
        (loop[(index + 1) % len(loop)], vertex)
        for index, vertex in enumerate(loop)
    ]


def add_hole(
    section: ExternalSection,
    builder: ExternalSectionBuilder,
    hole_type: str,
    *,
    square_radius: float | None = None,
    hex_radius: float | None = None,
    circle_radius: float | None = None,
    keyway_bore: float | None = None,
    keyway_width: float | None = None,
    keyway_bore_plus_depth: float | None = None,
) -> list[Edge]:
    if hole_type == "None":
        center = builder.vertex(0.0, 0.0)
        section.vertices[center] = (0.0, 0.0)
        for index, current in enumerate(section.root_loop):
            following = section.root_loop[(index + 1) % len(section.root_loop)]
            section.triangles.append((center, following, current))
        return []

    _add_hollow_core(section, builder)
    if hole_type == "Hollow":
        return []

    hole_loop: list[int]
    if hole_type == "SQR" and square_radius is not None:
        hole_loop = [
            builder.polar_vertex(square_radius, index * math.pi / 2)
            for index in range(4)
        ]
    elif hole_type == "HEX" and hex_radius is not None:
        hole_loop = [
            builder.polar_vertex(hex_radius, index * math.pi / 3)
            for index in range(6)
        ]
    elif hole_type == "CIR" and circle_radius is not None:
        step = 2 * math.pi / 300
        hole_loop = [
            builder.polar_vertex(circle_radius, (index + 0.5) * step)
            for index in range(300)
        ]
    elif (
        hole_type == "KW"
        and keyway_bore is not None
        and keyway_width is not None
        and keyway_bore_plus_depth is not None
    ):
        radius = keyway_bore / 2.0
        start_degrees = math.degrees(math.asin((keyway_width / 2.0) / radius))
        first_grid_index = math.ceil(start_degrees / 1.8)
        last_grid_index = math.floor((360.0 - start_degrees) / 1.8)
        hole_loop = [builder.polar_vertex(radius, math.radians(start_degrees))]
        hole_loop.extend(
            builder.polar_vertex(radius, math.radians(index * 1.8))
            for index in range(first_grid_index, last_grid_index + 1)
        )
        hole_loop.append(
            builder.polar_vertex(radius, math.radians(360.0 - start_degrees))
        )
        outer_x = keyway_bore_plus_depth - radius
        hole_loop.append(builder.vertex(outer_x, -keyway_width / 2.0))
        hole_loop.append(builder.vertex(outer_x, keyway_width / 2.0))
    else:
        raise ValueError(f"Incomplete hole parameters for {hole_type}")

    for vertex in hole_loop:
        section.vertices[vertex] = builder.coordinates(vertex)

    sorted_hole_loop = _sorted_loop(section, hole_loop)
    _triangulate_annulus(section, sorted_hole_loop, section.polygon)
    return _inner_boundary(sorted_hole_loop)
