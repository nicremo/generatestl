from __future__ import annotations

import math

from app.screws.geometry import (
    ThreadEnds,
    ThreadSpec,
    append_ring_band,
    append_wall_grid,
    internal_thread_columns,
    station_vectors,
    thread_sides,
    thread_wrap_shift,
)
from app.screws.head import hex_chamfer, hex_clip_radius, polygon_radius
from app.screws.profiles import profile_depth, profile_points
from app.stl import Facet, Point3D, write_binary_stl
from app.tag import build_screw_nut_tag


def _outline_radii(shape: str, width: float, angles: list[float]) -> list[float]:
    if shape == "hex":
        clip = hex_clip_radius(width)
        return [min(polygon_radius(angle, width, 6), clip) for angle in angles]
    if shape == "square":
        return [polygon_radius(angle, width, 4) for angle in angles]
    return [width / 2.0] * len(angles)


def _chamfer_sizes(shape: str, width: float, chamfer: float, height: float) -> tuple[float, float]:
    if shape == "hex":
        size = hex_chamfer(width)
        return size, size * math.tan(math.radians(30.0))
    size = chamfer * height
    return size, size


def build_nut_facets(request) -> list[Facet]:
    major_radius = request.d / 2.0
    points = profile_points(request.profile)
    depth = profile_depth(request.profile) * request.pitch
    root_radius = major_radius - depth
    sides = thread_sides(major_radius, request.resolution, request.starts)
    stations = station_vectors(sides)
    angles = [2.0 * math.pi * index / sides for index in range(sides)]

    height = request.nut_thickness
    scale = 1.0 / math.cos(math.pi / sides)
    offset = 2.0 * request.nut_clearance
    entry_bevel = 0.05 * height
    inner_bevel_on = request.nut_bevel in ("auto", "inside", "both")
    outer_chamfer_on = request.nut_bevel in ("auto", "outside", "both")
    entry_bottom = entry_bevel if inner_bevel_on and not request.nut_flush else 0.0
    entry_top = entry_bevel if inner_bevel_on else 0.0

    spec = ThreadSpec(
        major_radius=major_radius,
        root_radius=root_radius,
        pitch=request.pitch,
        starts=request.starts,
        left_handed=request.left_handed,
        profile=points,
    )
    ends = ThreadEnds(
        bottom_z=0.0,
        top_z=height,
        thread_from=0.0,
        thread_to=height,
        bottom_lead=0.25 * request.pitch,
        top_lead=0.25 * request.pitch,
    )

    facets: list[Facet] = []
    hole_columns = internal_thread_columns(
        stations,
        spec,
        ends,
        scale=scale,
        offset=offset,
        entry_bevel_bottom=entry_bottom,
        entry_bevel_top=entry_top,
    )
    append_wall_grid(
        facets, hole_columns, wrap_shift=thread_wrap_shift(spec), reverse=True
    )

    outline = _outline_radii(request.nut_shape, request.nut_width, angles)
    chamfer_size, chamfer_height = _chamfer_sizes(
        request.nut_shape, request.nut_width, request.nut_chamfer, height
    )
    peak = max(outline)
    chamfer_bottom = outer_chamfer_on and not request.nut_flush
    chamfer_top = outer_chamfer_on
    slope = math.sqrt(3.0) if request.nut_shape == "hex" else 1.0

    def shell_radius(index: int, distance_from_face: float, chamfered: bool) -> float:
        if not chamfered:
            return outline[index]
        return min(outline[index], peak - chamfer_size + distance_from_face * slope)

    shell_columns: list[list[Point3D]] = []
    level_bottom = min(chamfer_height, height / 2.0)
    level_top = height - level_bottom
    for index, (cosine, sine) in enumerate(stations):
        column = [
            (
                shell_radius(index, 0.0, chamfer_bottom) * cosine,
                shell_radius(index, 0.0, chamfer_bottom) * sine,
                0.0,
            ),
            (
                shell_radius(index, level_bottom, chamfer_bottom) * cosine,
                shell_radius(index, level_bottom, chamfer_bottom) * sine,
                level_bottom,
            ),
            (
                shell_radius(index, level_bottom, chamfer_top) * cosine,
                shell_radius(index, level_bottom, chamfer_top) * sine,
                level_top,
            ),
            (
                shell_radius(index, 0.0, chamfer_top) * cosine,
                shell_radius(index, 0.0, chamfer_top) * sine,
                height,
            ),
        ]
        shell_columns.append(column)
    append_wall_grid(facets, shell_columns)

    bottom_hole_ring = [column[0] for column in hole_columns]
    top_hole_ring = [column[-1] for column in hole_columns]
    bottom_shell_ring = [column[0] for column in shell_columns]
    top_shell_ring = [column[-1] for column in shell_columns]
    append_ring_band(facets, bottom_hole_ring, bottom_shell_ring, facing_up=False)
    append_ring_band(facets, top_hole_ring, top_shell_ring, facing_up=True)
    return facets


def generate_screw_nut(request) -> bytes:
    facets = build_nut_facets(request)
    tag = build_screw_nut_tag(
        request.d,
        request.pitch,
        request.profile,
        request.nut_shape,
        request.nut_width,
        request.nut_thickness,
    )
    return write_binary_stl(tag, facets)
