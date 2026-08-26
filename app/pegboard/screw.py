from __future__ import annotations

from app.pegboard.geometry import (
    HEAD_LOW_DIAMETER,
    HEAD_LOW_HEIGHT,
    HEAD_STANDARD_BASE_DIAMETER,
    HEAD_STANDARD_CONE_HEIGHT,
    HEAD_STANDARD_DIAMETER,
    HEAD_STANDARD_HEIGHT,
    SCREW_MAJOR_RADIUS,
    SCREW_ROOT_RADIUS,
    SCREW_THREAD_LENGTH,
    SIDES_BY_RESOLUTION,
    THREAD_PITCH,
    trapezoid_profile,
)
from app.screws.geometry import (
    ThreadEnds,
    ThreadSpec,
    append_disk,
    append_ring_band,
    append_wall_grid,
    station_vectors,
    thread_columns,
    thread_wrap_shift,
)
from app.stl import Facet, Point3D, write_binary_stl
from app.tag import build_pegboard_screw_tag


def _ring(stations, radius: float, z_value: float) -> list[Point3D]:
    return [(radius * cosine, radius * sine, z_value) for cosine, sine in stations]


def build_screw_facets(request) -> list[Facet]:
    sides = SIDES_BY_RESOLUTION[request.resolution]
    stations = station_vectors(sides)
    facets: list[Facet] = []

    if request.screw_style == "standard":
        head_radius = HEAD_STANDARD_DIAMETER / 2.0
        base_radius = HEAD_STANDARD_BASE_DIAMETER / 2.0
        head_height = HEAD_STANDARD_HEIGHT
        base_ring = _ring(stations, base_radius, 0.0)
        cone_ring = _ring(stations, head_radius, HEAD_STANDARD_CONE_HEIGHT)
        top_ring = _ring(stations, head_radius, head_height)
        append_disk(facets, base_ring, (0.0, 0.0, 0.0), facing_up=False)
        append_wall_grid(
            facets,
            [
                [base_ring[index], cone_ring[index], top_ring[index]]
                for index in range(sides)
            ],
        )
    else:
        head_radius = HEAD_LOW_DIAMETER / 2.0
        head_height = HEAD_LOW_HEIGHT
        base_ring = _ring(stations, head_radius, 0.0)
        top_ring = _ring(stations, head_radius, head_height)
        append_disk(facets, base_ring, (0.0, 0.0, 0.0), facing_up=False)
        append_wall_grid(
            facets, [[base_ring[index], top_ring[index]] for index in range(sides)]
        )

    shank_ring = _ring(stations, SCREW_ROOT_RADIUS, head_height)
    append_ring_band(facets, shank_ring, top_ring, facing_up=True)

    depth_units = (SCREW_MAJOR_RADIUS - SCREW_ROOT_RADIUS) / THREAD_PITCH
    spec = ThreadSpec(
        major_radius=SCREW_MAJOR_RADIUS,
        root_radius=SCREW_ROOT_RADIUS,
        pitch=THREAD_PITCH,
        starts=1,
        left_handed=True,
        profile=trapezoid_profile(depth_units),
    )
    top_z = head_height + SCREW_THREAD_LENGTH
    ends = ThreadEnds(
        bottom_z=head_height,
        top_z=top_z,
        thread_from=head_height,
        thread_to=top_z,
        bottom_lead=THREAD_PITCH,
        top_lead=THREAD_PITCH,
    )
    columns = thread_columns(stations, spec, ends)
    append_wall_grid(facets, columns, wrap_shift=thread_wrap_shift(spec))
    append_disk(
        facets, [column[-1] for column in columns], (0.0, 0.0, top_z), facing_up=True
    )
    return facets


def generate_pegboard_screw(request) -> bytes:
    facets = build_screw_facets(request)
    tag = build_pegboard_screw_tag(request.screw_style)
    return write_binary_stl(tag, facets)
