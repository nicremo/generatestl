from __future__ import annotations

import math

from app.stl import Facet, Point3D, write_binary_stl
from app.tag import build_bearing_tag


CIRCLE_POINTS = 300
RETENTION_RADIUS_OFFSET = 1.0
RETENTION_VERTICAL_OFFSET = 0.5
RETENTION_TILT_OFFSET = 2.0
MIN_THICKNESS = 1.25

Profile = list[tuple[float, float]]


def gap_center_diameter(outer: float, bore: float) -> float:
    return bore + (outer - bore) / 2.0 - RETENTION_RADIUS_OFFSET

def slider_inner_diameter(outer: float, bore: float) -> float:
    return bore + (outer - bore) / 3.0


def slider_outer_diameter(outer: float, bore: float) -> float:
    return bore + 2.0 * (outer - bore) / 3.0


def _retention_heights(width: float) -> tuple[float, float, float, float]:
    low = RETENTION_VERTICAL_OFFSET
    tilt = RETENTION_VERTICAL_OFFSET + RETENTION_TILT_OFFSET
    return low, tilt, width - tilt, width - low


def _inner_ring(bore: float, outer_min: float, outer_max: float, width: float) -> Profile:
    low, tilt, upper_tilt, upper_low = _retention_heights(width)
    return [
        (bore / 2.0, 0.0),
        (outer_min, 0.0),
        (outer_min, low),
        (outer_max, tilt),
        (outer_max, upper_tilt),
        (outer_min, upper_low),
        (outer_min, width),
        (bore / 2.0, width),
    ]


def _outer_ring(outer: float, inner_min: float, inner_max: float, width: float) -> Profile:
    low, tilt, upper_tilt, upper_low = _retention_heights(width)
    return [
        (outer / 2.0, 0.0),
        (outer / 2.0, width),
        (inner_min, width),
        (inner_min, upper_low),
        (inner_max, upper_tilt),
        (inner_max, tilt),
        (inner_min, low),
        (inner_min, 0.0),
    ]


def _slider_ring(inner_max: float, outer_min: float, width: float) -> Profile:
    low, tilt, upper_tilt, upper_low = _retention_heights(width)
    inner_min = inner_max - RETENTION_RADIUS_OFFSET
    outer_max = outer_min + RETENTION_RADIUS_OFFSET
    return [
        (inner_max, 0.0),
        (outer_min, 0.0),
        (outer_min, low),
        (outer_max, tilt),
        (outer_max, upper_tilt),
        (outer_min, upper_low),
        (outer_min, width),
        (inner_max, width),
        (inner_max, upper_low),
        (inner_min, upper_tilt),
        (inner_min, tilt),
        (inner_max, low),
    ]


def bearing_profiles(
    rings: int, outer: float, bore: float, width: float, clearance: float
) -> list[Profile]:
    if rings == 2:
        gap = gap_center_diameter(outer, bore)
        inner_outer_min = (gap - clearance) / 2.0
        outer_inner_min = (gap + clearance) / 2.0
        return [
            _inner_ring(
                bore, inner_outer_min, inner_outer_min + RETENTION_RADIUS_OFFSET, width
            ),
            _outer_ring(
                outer, outer_inner_min, outer_inner_min + RETENTION_RADIUS_OFFSET, width
            ),
        ]
    slider_inner = slider_inner_diameter(outer, bore)
    slider_outer = slider_outer_diameter(outer, bore)
    inner_outer_max = slider_inner / 2.0 - clearance
    outer_inner_min = slider_outer / 2.0 + clearance
    inner_profile = [
        (bore / 2.0, 0.0),
        (inner_outer_max, 0.0),
        (inner_outer_max, _retention_heights(width)[0]),
        (inner_outer_max - RETENTION_RADIUS_OFFSET, _retention_heights(width)[1]),
        (inner_outer_max - RETENTION_RADIUS_OFFSET, _retention_heights(width)[2]),
        (inner_outer_max, _retention_heights(width)[3]),
        (inner_outer_max, width),
        (bore / 2.0, width),
    ]
    return [
        inner_profile,
        _slider_ring(slider_inner / 2.0, slider_outer / 2.0, width),
        _outer_ring(
            outer, outer_inner_min, outer_inner_min + RETENTION_RADIUS_OFFSET, width
        ),
    ]


def _circle(radius: float, z_value: float) -> list[Point3D]:
    return [
        (
            math.cos(index * 2.0 * math.pi / CIRCLE_POINTS) * radius,
            math.sin(index * 2.0 * math.pi / CIRCLE_POINTS) * radius,
            z_value,
        )
        for index in range(CIRCLE_POINTS)
    ]


def _append_strip(facets: list[Facet], first: list[Point3D], second: list[Point3D]) -> None:
    for index in range(CIRCLE_POINTS):
        next_index = (index + 1) % CIRCLE_POINTS
        _raw_triangle(facets, first[index], first[next_index], second[index])
        _raw_triangle(facets, first[next_index], second[next_index], second[index])


def _raw_triangle(facets: list[Facet], a: Point3D, b: Point3D, c: Point3D) -> None:
    ux, uy, uz = (b[index] - a[index] for index in range(3))
    vx, vy, vz = (c[index] - a[index] for index in range(3))
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    length = math.sqrt(nx * nx + ny * ny + nz * nz)
    normal = (nx / length, ny / length, nz / length) if length > 0.0 else (0.0, 0.0, 0.0)
    facets.append((normal, a, b, c, 0))


def build_bearing_facets(request) -> list[Facet]:
    facets: list[Facet] = []
    for profile in bearing_profiles(
        request.rings,
        request.outer_diameter,
        request.bore_diameter,
        request.width,
        request.clearance,
    ):
        for index in range(len(profile)):
            first_radius, first_height = profile[index]
            second_radius, second_height = profile[(index + 1) % len(profile)]
            _append_strip(
                facets,
                _circle(first_radius, first_height),
                _circle(second_radius, second_height),
            )
    return facets


def generate_bearing(request) -> bytes:
    facets = build_bearing_facets(request)
    tag = build_bearing_tag(
        request.rings,
        request.outer_diameter,
        request.bore_diameter,
        request.width,
        request.clearance,
    )
    return write_binary_stl(tag, facets)
