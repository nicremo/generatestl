from __future__ import annotations

from app.screws.geometry import (
    append_ring_band,
    append_wall_grid,
    segments,
    station_vectors,
)
from app.stl import Facet, Point3D, write_binary_stl
from app.tag import build_washer_tag


def build_washer_facets(request) -> list[Facet]:
    outer_radius = request.washer_od / 2.0
    inner_radius = request.washer_id / 2.0
    height = request.washer_height
    chamfer = height / 2.0 * request.washer_chamfer
    sides = segments(outer_radius, request.resolution)
    stations = station_vectors(sides)

    facets: list[Facet] = []
    outer_columns: list[list[Point3D]] = []
    inner_columns: list[list[Point3D]] = []
    level_bottom = min(chamfer, height / 2.0)
    level_top = height - level_bottom
    for cosine, sine in stations:
        face_radius = outer_radius - chamfer
        outer_columns.append(
            [
                (face_radius * cosine, face_radius * sine, 0.0),
                (outer_radius * cosine, outer_radius * sine, level_bottom),
                (outer_radius * cosine, outer_radius * sine, level_top),
                (face_radius * cosine, face_radius * sine, height),
            ]
        )
        inner_columns.append(
            [
                (inner_radius * cosine, inner_radius * sine, 0.0),
                (inner_radius * cosine, inner_radius * sine, height),
            ]
        )
    append_wall_grid(facets, outer_columns)
    append_wall_grid(facets, inner_columns, reverse=True)
    append_ring_band(
        facets,
        [column[0] for column in inner_columns],
        [column[0] for column in outer_columns],
        facing_up=False,
    )
    append_ring_band(
        facets,
        [column[-1] for column in inner_columns],
        [column[-1] for column in outer_columns],
        facing_up=True,
    )
    return facets


def generate_washer(request) -> bytes:
    facets = build_washer_facets(request)
    tag = build_washer_tag(request.washer_id, request.washer_od, request.washer_height)
    return write_binary_stl(tag, facets)
