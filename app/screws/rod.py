from __future__ import annotations

import math

from app.screws.geometry import (
    ThreadEnds,
    ThreadSpec,
    append_disk,
    append_wall_grid,
    station_vectors,
    thread_columns,
    thread_sides,
    thread_wrap_shift,
)
from app.screws.head import build_head
from app.screws.profiles import profile_depth, profile_points
from app.stl import Facet, write_binary_stl
from app.tag import build_screw_rod_tag


def _lead_length(*, beveled: bool, blunt: bool, pitch: float, starts: int) -> float:
    if beveled:
        return 0.0
    if blunt:
        return pitch * starts
    return 0.25 * pitch


def build_rod_facets(request) -> list[Facet]:
    major_radius = (request.d - request.undersize) / 2.0
    points = profile_points(request.profile)
    depth = profile_depth(request.profile) * request.pitch
    root_radius = major_radius - depth
    sides = thread_sides(major_radius, request.resolution, request.starts)
    stations = station_vectors(sides)

    facets: list[Facet] = []
    junction = 0.0
    if request.head != "none":
        head_facets, junction, _ = build_head(
            request.head,
            stations,
            root_radius,
            request.head_diameter,
            request.head_height if request.head != "flat" else 0.0,
            request.drive,
            request.drive_size or 0.0,
            request.drive_depth or 0.0,
        )
        facets.extend(head_facets)

    bottom_z = junction
    top_z = junction + request.length if request.head != "flat" else request.length
    bevel_bottom = request.head == "none" and request.rod_bevel in ("bottom", "both")
    bevel_top = request.rod_bevel in ("top", "both")
    blunt_bottom = request.blunt_start in ("bottom", "both")
    blunt_top = request.blunt_start in ("top", "both")
    ends = ThreadEnds(
        bottom_z=bottom_z,
        top_z=top_z,
        thread_from=bottom_z + request.end_length,
        thread_to=top_z,
        bottom_lead=_lead_length(
            beveled=bevel_bottom,
            blunt=blunt_bottom or request.head != "none",
            pitch=request.pitch,
            starts=request.starts,
        ),
        top_lead=_lead_length(
            beveled=bevel_top,
            blunt=blunt_top,
            pitch=request.pitch,
            starts=request.starts,
        ),
    )
    spec = ThreadSpec(
        major_radius=major_radius,
        root_radius=root_radius,
        pitch=request.pitch,
        starts=request.starts,
        left_handed=request.left_handed,
        profile=points,
    )

    def clamp(radius: float, z_value: float) -> float:
        limited = radius
        if bevel_bottom:
            limited = min(limited, root_radius + (z_value - bottom_z))
        if bevel_top:
            limited = min(limited, root_radius + (top_z - z_value))
        return limited

    columns = thread_columns(
        stations,
        spec,
        ends,
        radius_clamp=clamp if (bevel_bottom or bevel_top) else None,
    )
    append_wall_grid(facets, columns, wrap_shift=thread_wrap_shift(spec))

    if request.head == "none":
        append_disk(
            facets,
            [column[0] for column in columns],
            (0.0, 0.0, bottom_z),
            facing_up=False,
        )
    append_disk(
        facets,
        [column[-1] for column in columns],
        (0.0, 0.0, top_z),
        facing_up=True,
    )
    return facets


def flat_head_junction(request) -> float:
    major_radius = (request.d - request.undersize) / 2.0
    depth = profile_depth(request.profile) * request.pitch
    return request.head_diameter / 2.0 - (major_radius - depth)


def generate_screw_rod(request) -> bytes:
    facets = build_rod_facets(request)
    tag = build_screw_rod_tag(
        request.d,
        request.pitch,
        request.profile,
        request.length,
        request.starts,
        left_handed=request.left_handed,
        head=request.head,
        head_diameter=request.head_diameter,
        head_height=request.head_height,
        drive=request.drive,
        drive_size=request.drive_size,
    )
    return write_binary_stl(tag, facets)
