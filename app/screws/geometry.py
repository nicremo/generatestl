from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.stl import Facet, Point3D


RESOLUTION_GRID = {4: (1.0, 0.1), 3: (2.0, 0.15), 2: (2.0, 0.2), 1: (4.0, 0.4)}


def segments(radius: float, resolution: int) -> int:
    angle, size = RESOLUTION_GRID[resolution]
    return math.ceil(max(5.0, min(360.0 / angle, abs(radius) * 2.0 * math.pi / size)))


def quantize_up(value: int, step: int) -> int:
    return ((value + step - 1) // step) * step


def thread_sides(major_radius: float, resolution: int, starts: int) -> int:
    step = 12 * starts // math.gcd(12, starts)
    return quantize_up(segments(major_radius, resolution), step)


def station_vectors(count: int) -> list[tuple[float, float]]:
    return [
        (math.cos(2.0 * math.pi * index / count), math.sin(2.0 * math.pi * index / count))
        for index in range(count)
    ]


def append_triangle(facets: list[Facet], first: Point3D, second: Point3D, third: Point3D) -> None:
    ux, uy, uz = (second[index] - first[index] for index in range(3))
    vx, vy, vz = (third[index] - first[index] for index in range(3))
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    length = math.sqrt(nx * nx + ny * ny + nz * nz)
    if length < 1e-12:
        return
    facets.append(((nx / length, ny / length, nz / length), first, second, third, 0))


def append_quad(
    facets: list[Facet],
    lower_first: Point3D,
    lower_second: Point3D,
    upper_second: Point3D,
    upper_first: Point3D,
) -> None:
    append_triangle(facets, lower_first, lower_second, upper_second)
    append_triangle(facets, lower_first, upper_second, upper_first)


def append_wall_grid(
    facets: list[Facet],
    columns: Sequence[Sequence[Point3D]],
    *,
    wrap_shift: int = 0,
    reverse: bool = False,
) -> None:
    count = len(columns)
    for index in range(count):
        next_index = (index + 1) % count
        shift = wrap_shift if next_index == 0 else 0
        current = columns[index]
        upcoming = columns[next_index]
        for row in range(len(current) - 1):
            other = row + shift
            if other < 0 or other + 1 >= len(upcoming):
                continue
            corners = (current[row], upcoming[other], upcoming[other + 1], current[row + 1])
            if reverse:
                append_quad(facets, corners[1], corners[0], corners[3], corners[2])
            else:
                append_quad(facets, *corners)


def append_disk(
    facets: list[Facet],
    ring: Sequence[Point3D],
    center: Point3D,
    *,
    facing_up: bool,
) -> None:
    count = len(ring)
    for index in range(count):
        first = ring[index]
        second = ring[(index + 1) % count]
        if facing_up:
            append_triangle(facets, center, first, second)
        else:
            append_triangle(facets, center, second, first)


def append_ring_band(
    facets: list[Facet],
    inner: Sequence[Point3D],
    outer: Sequence[Point3D],
    *,
    facing_up: bool,
) -> None:
    count = len(inner)
    for index in range(count):
        next_index = (index + 1) % count
        if facing_up:
            append_quad(
                facets, inner[index], outer[index], outer[next_index], inner[next_index]
            )
        else:
            append_quad(
                facets, inner[index], inner[next_index], outer[next_index], outer[index]
            )


@dataclass(frozen=True)
class ThreadSpec:
    major_radius: float
    root_radius: float
    pitch: float
    starts: int
    left_handed: bool
    profile: Sequence[tuple[float, float]]


@dataclass(frozen=True)
class ThreadEnds:
    bottom_z: float
    top_z: float
    thread_from: float
    thread_to: float
    bottom_lead: float
    top_lead: float


def _depth_factor(z_value: float, ends: ThreadEnds) -> float:
    if z_value <= ends.thread_from or z_value >= ends.thread_to:
        return 0.0
    scale = 1.0
    if ends.bottom_lead > 0.0:
        scale = min(scale, (z_value - ends.thread_from) / ends.bottom_lead)
    if ends.top_lead > 0.0:
        scale = min(scale, (ends.thread_to - z_value) / ends.top_lead)
    scale = max(0.0, min(1.0, scale))
    return scale * (2.0 - scale)


def thread_columns(
    stations: Sequence[tuple[float, float]],
    spec: ThreadSpec,
    ends: ThreadEnds,
    *,
    radius_clamp: Callable[[float, float], float] | None = None,
    end_radius: float | None = None,
) -> list[list[Point3D]]:
    count = len(stations)
    lead = spec.pitch * spec.starts
    direction = -1.0 if spec.left_handed else 1.0
    period_min = math.floor((ends.bottom_z - lead) / spec.pitch) - 1
    period_max = math.ceil((ends.top_z + lead) / spec.pitch) + 1
    ring_bottom = end_radius if end_radius is not None else spec.root_radius
    ring_top = ring_bottom

    columns: list[list[Point3D]] = []
    for index in range(count):
        cosine, sine = stations[index]
        phase = direction * (index / count) * lead
        column: list[Point3D] = []
        for period in range(period_min, period_max + 1):
            for axial, radial in spec.profile:
                z_value = phase + (period + axial) * spec.pitch
                if z_value <= ends.bottom_z:
                    column.append(
                        (ring_bottom * cosine, ring_bottom * sine, ends.bottom_z)
                    )
                    continue
                if z_value >= ends.top_z:
                    column.append((ring_top * cosine, ring_top * sine, ends.top_z))
                    continue
                surface = spec.major_radius + radial * spec.pitch
                radius = spec.root_radius + (surface - spec.root_radius) * _depth_factor(
                    z_value, ends
                )
                if radius_clamp is not None:
                    radius = radius_clamp(radius, z_value)
                column.append((radius * cosine, radius * sine, z_value))
        columns.append(column)
    return columns


def thread_wrap_shift(spec: ThreadSpec) -> int:
    shift = spec.starts * len(spec.profile)
    return -shift if spec.left_handed else shift


def internal_thread_columns(
    stations: Sequence[tuple[float, float]],
    spec: ThreadSpec,
    ends: ThreadEnds,
    *,
    scale: float,
    offset: float,
    entry_bevel_bottom: float,
    entry_bevel_top: float,
) -> list[list[Point3D]]:
    count = len(stations)
    lead = spec.pitch * spec.starts
    direction = -1.0 if spec.left_handed else 1.0
    period_min = math.floor((ends.bottom_z - lead) / spec.pitch) - 1
    period_max = math.ceil((ends.top_z + lead) / spec.pitch) + 1
    groove_radius = spec.major_radius * scale + offset
    ring_bottom = groove_radius + entry_bevel_bottom
    ring_top = groove_radius + entry_bevel_top

    columns: list[list[Point3D]] = []
    for index in range(count):
        cosine, sine = stations[index]
        phase = direction * (index / count) * lead
        column: list[Point3D] = []
        for period in range(period_min, period_max + 1):
            for axial, radial in spec.profile:
                z_value = phase + (period + axial) * spec.pitch
                if z_value <= ends.bottom_z:
                    column.append(
                        (ring_bottom * cosine, ring_bottom * sine, ends.bottom_z)
                    )
                    continue
                if z_value >= ends.top_z:
                    column.append((ring_top * cosine, ring_top * sine, ends.top_z))
                    continue
                surface = spec.major_radius + radial * spec.pitch
                faded = groove_radius - (
                    groove_radius - (surface * scale + offset)
                ) * _depth_factor(z_value, ends)
                if entry_bevel_bottom > 0.0:
                    faded = max(
                        faded,
                        groove_radius + entry_bevel_bottom - (z_value - ends.bottom_z),
                    )
                if entry_bevel_top > 0.0:
                    faded = max(
                        faded,
                        groove_radius + entry_bevel_top - (ends.top_z - z_value),
                    )
                column.append((faded * cosine, faded * sine, z_value))
        columns.append(column)
    return columns


def signed_volume(facets: Sequence[Facet]) -> float:
    total = 0.0
    for _, first, second, third, _ in facets:
        total += (
            first[0] * (second[1] * third[2] - second[2] * third[1])
            - first[1] * (second[0] * third[2] - second[2] * third[0])
            + first[2] * (second[0] * third[1] - second[1] * third[0])
        )
    return total / 6.0
