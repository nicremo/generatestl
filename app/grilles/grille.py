from __future__ import annotations

import math

from app.plates import CircleHole, HexHole, PlateBuilder, RectHole
from app.screws.geometry import append_ring_band, append_wall_grid, station_vectors
from app.stl import Facet, Point3D, write_binary_stl
from app.tag import build_grille_tag


SAMPLES_PER_EDGE = 12


def _pattern_grid(field: float, period: float) -> tuple[int, float]:
    count = max(1, math.floor(field / period))
    start = -field / 2.0 + (field - count * period) / 2.0
    return count, start


def _field_layout(request) -> tuple[list[float], list[float], list[tuple[int, int]], object]:
    if request.pattern == "solid":
        half = request.field_width / 2.0
        depth_half = request.field_depth / 2.0
        return [-half, half], [-depth_half, depth_half], [], None
    if request.pattern in ("hex", "circles"):
        period = request.hole_spacing
        count_x, start_x = _pattern_grid(request.field_width, period)
        count_y, start_y = _pattern_grid(request.field_depth, period)
        x_borders = [start_x + index * period for index in range(count_x + 1)]
        y_borders = [start_y + index * period for index in range(count_y + 1)]
        hole = (
            HexHole(request.hole_size)
            if request.pattern == "hex"
            else CircleHole(request.hole_size / 2.0)
        )
        cells = [(column, row) for column in range(count_x) for row in range(count_y)]
        return x_borders, y_borders, cells, hole
    vertical = request.slat_direction == "vertical"
    across_period = request.slat_gap + request.slat_width
    along_period = request.slot_length + request.slat_width
    width_period = across_period if vertical else along_period
    depth_period = along_period if vertical else across_period
    count_x, start_x = _pattern_grid(request.field_width, width_period)
    count_y, start_y = _pattern_grid(request.field_depth, depth_period)
    x_borders = [start_x + index * width_period for index in range(count_x + 1)]
    y_borders = [start_y + index * depth_period for index in range(count_y + 1)]
    hole_width = request.slat_gap if vertical else request.slot_length
    hole_depth = request.slot_length if vertical else request.slat_gap
    cells = [(column, row) for column in range(count_x) for row in range(count_y)]
    return x_borders, y_borders, cells, ("slot", hole_width, hole_depth)


def _add_pattern_cells(builder: PlateBuilder, cells, hole_spec) -> None:
    for column, row in cells:
        if hole_spec is None:
            builder.add_cell(column, row)
            continue
        if isinstance(hole_spec, (CircleHole, HexHole)):
            builder.add_cell(column, row, hole=hole_spec)
            continue
        _, hole_width, hole_depth = hole_spec
        x0 = (builder.x_borders[column] + builder.x_borders[column + 1]) / 2.0
        y0 = (builder.y_borders[row] + builder.y_borders[row + 1]) / 2.0
        builder.add_cell(
            column,
            row,
            hole=RectHole(
                x0 - hole_width / 2.0,
                y0 - hole_depth / 2.0,
                x0 + hole_width / 2.0,
                y0 + hole_depth / 2.0,
            ),
        )


def _build_rect_grille(request) -> list[Facet]:
    field_x, field_y, cells, hole_spec = _field_layout(request)
    x_borders = [-request.grille_width / 2.0, *field_x, request.grille_width / 2.0]
    y_borders = [-request.grille_depth / 2.0, *field_y, request.grille_depth / 2.0]
    builder = PlateBuilder(x_borders, y_borders, request.thickness, SAMPLES_PER_EDGE)

    last_column = len(x_borders) - 2
    last_row = len(y_borders) - 2
    mount = (
        CircleHole(request.mount_hole_d / 2.0) if request.mount_holes == 4 else None
    )
    for column in range(len(x_borders) - 1):
        for row in range(len(y_borders) - 1):
            inner_column = 1 <= column <= last_column - 1
            inner_row = 1 <= row <= last_row - 1
            if inner_column and inner_row:
                continue
            corner = (column in (0, last_column)) and (row in (0, last_row))
            builder.add_cell(column, row, hole=mount if corner else None)
    _add_pattern_cells_offset(builder, cells, hole_spec)
    if request.pattern == "solid":
        builder.add_cell(1, 1)
    builder.add_outline_walls()
    return builder.facets


def _add_pattern_cells_offset(builder: PlateBuilder, cells, hole_spec) -> None:
    shifted = [(column + 1, row + 1) for column, row in cells]
    _add_pattern_cells(builder, shifted, hole_spec)


def _build_round_grille(request) -> list[Facet]:
    field_x, field_y, cells, hole_spec = _field_layout(request)
    builder = PlateBuilder(field_x, field_y, request.thickness, SAMPLES_PER_EDGE)
    _add_pattern_cells(builder, cells, hole_spec)
    if request.pattern == "solid":
        builder.add_cell(0, 0)

    outline: list[tuple[float, float]] = []
    x_first, x_last = field_x[0], field_x[-1]
    y_first, y_last = field_y[0], field_y[-1]
    for column in range(len(field_x) - 1):
        outline.extend(builder._segment((field_x[column], y_first), (field_x[column + 1], y_first)))
    for row in range(len(field_y) - 1):
        outline.extend(builder._segment((x_last, field_y[row]), (x_last, field_y[row + 1])))
    for column in range(len(field_x) - 1, 0, -1):
        outline.extend(builder._segment((field_x[column], y_last), (field_x[column - 1], y_last)))
    for row in range(len(field_y) - 1, 0, -1):
        outline.extend(builder._segment((x_first, field_y[row]), (x_first, field_y[row - 1])))

    radius = request.diameter / 2.0
    count = len(outline)
    start_angle = math.atan2(outline[0][1], outline[0][0])
    circle = [
        (
            radius * math.cos(start_angle + 2.0 * math.pi * index / count),
            radius * math.sin(start_angle + 2.0 * math.pi * index / count),
        )
        for index in range(count)
    ]
    field_top = [(x, y, request.thickness) for x, y in outline]
    field_bottom = [(x, y, 0.0) for x, y in outline]
    circle_top = [(x, y, request.thickness) for x, y in circle]
    circle_bottom = [(x, y, 0.0) for x, y in circle]
    append_ring_band(builder.facets, field_top, circle_top, facing_up=True)
    append_ring_band(builder.facets, field_bottom, circle_bottom, facing_up=False)
    append_wall_grid(
        builder.facets,
        [[circle_bottom[index], circle_top[index]] for index in range(count)],
    )
    return builder.facets


def build_grille_facets(request) -> list[Facet]:
    if request.shape == "round":
        return _build_round_grille(request)
    return _build_rect_grille(request)


def generate_grille(request) -> bytes:
    facets = build_grille_facets(request)
    tag = build_grille_tag(
        request.shape,
        request.grille_width if request.shape == "rect" else request.diameter,
        request.grille_depth if request.shape == "rect" else request.diameter,
        request.thickness,
        request.pattern,
    )
    return write_binary_stl(tag, facets)


def grille_filename(request) -> str:
    from app.gears.bevel import BRAND_SUFFIX

    if request.shape == "round":
        return (
            f"grille-round-d{request.diameter:g}-{request.pattern}-{BRAND_SUFFIX}.stl"
        )
    return (
        f"grille-{request.grille_width:g}x{request.grille_depth:g}"
        f"-{request.pattern}-{BRAND_SUFFIX}.stl"
    )
