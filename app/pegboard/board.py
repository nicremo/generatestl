from __future__ import annotations

from collections.abc import Sequence

from app.pegboard.geometry import (
    BOARD_CREST_RADIUS,
    BOARD_GROOVE_RADIUS,
    PLAIN_HOLE_RADIUS,
    SIDES_BY_RESOLUTION,
    THREAD_PITCH,
    board_borders,
    hole_centers,
    trapezoid_profile,
)
from app.plates import CircleHole, PlateBuilder
from app.screws.geometry import (
    ThreadEnds,
    ThreadSpec,
    append_wall_grid,
    internal_thread_columns,
    station_vectors,
    thread_wrap_shift,
)
from app.stl import Facet, Point3D, write_binary_stl
from app.tag import build_pegboard_board_tag


def build_board_facets(request) -> list[Facet]:
    sides = SIDES_BY_RESOLUTION[request.resolution]
    thickness = request.thickness
    x_borders = board_borders(request.columns)
    y_borders = board_borders(request.rows)
    builder = PlateBuilder(x_borders, y_borders, thickness, sides // 4)

    depth_units = (BOARD_GROOVE_RADIUS - BOARD_CREST_RADIUS) / THREAD_PITCH
    spec = ThreadSpec(
        major_radius=BOARD_GROOVE_RADIUS,
        root_radius=BOARD_CREST_RADIUS,
        pitch=THREAD_PITCH,
        starts=1,
        left_handed=True,
        profile=trapezoid_profile(depth_units),
    )
    ends = ThreadEnds(
        bottom_z=0.0,
        top_z=thickness,
        thread_from=0.0,
        thread_to=thickness,
        bottom_lead=0.25 * THREAD_PITCH,
        top_lead=0.25 * THREAD_PITCH,
    )
    stations = station_vectors(sides)

    def thread_wall(
        facets: list[Facet],
        top_ring: Sequence[Point3D],
        bottom_ring: Sequence[Point3D],
        center: tuple[float, float],
    ) -> None:
        columns = internal_thread_columns(
            stations,
            spec,
            ends,
            scale=1.0,
            offset=0.0,
            entry_bevel_bottom=0.0,
            entry_bevel_top=0.0,
        )
        translated = [
            [(x + center[0], y + center[1], z) for x, y, z in column]
            for column in columns
        ]
        append_wall_grid(
            facets, translated, wrap_shift=thread_wrap_shift(spec), reverse=True
        )

    hole = CircleHole(BOARD_GROOVE_RADIUS if request.threaded else PLAIN_HOLE_RADIUS)
    xs = hole_centers(request.columns)
    ys = hole_centers(request.rows)
    for column in range(request.columns):
        for row in range(request.rows):
            builder.add_cell(
                column,
                row,
                hole=hole,
                center=(xs[column], ys[row]),
                wall_builder=thread_wall if request.threaded else None,
            )
    builder.add_outline_walls()
    return builder.facets


def generate_pegboard_board(request) -> bytes:
    facets = build_board_facets(request)
    tag = build_pegboard_board_tag(
        request.columns, request.rows, request.thickness, threaded=request.threaded
    )
    return write_binary_stl(tag, facets)
