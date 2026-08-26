from __future__ import annotations

import io
import zipfile

from app.gears.bevel import BRAND_SUFFIX, ZIP_README
from app.screws.geometry import append_disk, append_ring_band, append_wall_grid
from app.stl import Facet, Point3D, write_binary_stl
from app.tag import build_box_tag, build_box_lid_tag


def _rect_ring(half_width: float, half_depth: float, z_value: float) -> list[Point3D]:
    return [
        (half_width, -half_depth, z_value),
        (half_width, half_depth, z_value),
        (-half_width, half_depth, z_value),
        (-half_width, -half_depth, z_value),
    ]


def _wall(
    facets: list[Facet],
    lower: list[Point3D],
    upper: list[Point3D],
    *,
    reverse: bool = False,
) -> None:
    append_wall_grid(
        facets,
        [[lower[index], upper[index]] for index in range(len(lower))],
        reverse=reverse,
    )


def build_box_facets(request) -> list[Facet]:
    half_width = request.box_width / 2.0
    half_depth = request.box_depth / 2.0
    inner_half_width = half_width - request.wall
    inner_half_depth = half_depth - request.wall
    height = request.box_height
    floor = request.bottom

    facets: list[Facet] = []
    outer_bottom = _rect_ring(half_width, half_depth, 0.0)
    outer_top = _rect_ring(half_width, half_depth, height)
    inner_top = _rect_ring(inner_half_width, inner_half_depth, height)
    inner_floor = _rect_ring(inner_half_width, inner_half_depth, floor)

    append_disk(facets, outer_bottom, (0.0, 0.0, 0.0), facing_up=False)
    _wall(facets, outer_bottom, outer_top)
    append_ring_band(facets, inner_top, outer_top, facing_up=True)
    _wall(facets, inner_floor, inner_top, reverse=True)
    append_disk(facets, inner_floor, (0.0, 0.0, floor), facing_up=True)
    return facets


def build_lid_facets(request) -> list[Facet]:
    half_width = request.box_width / 2.0
    half_depth = request.box_depth / 2.0
    lip_half_width = half_width - request.wall - request.lid_clearance
    lip_half_depth = half_depth - request.wall - request.lid_clearance
    lip_inner_half_width = lip_half_width - request.wall
    lip_inner_half_depth = lip_half_depth - request.wall
    plate = request.lid_thickness
    lip_top = plate + request.lip_height

    facets: list[Facet] = []
    plate_bottom = _rect_ring(half_width, half_depth, 0.0)
    plate_top = _rect_ring(half_width, half_depth, plate)
    lip_outer_bottom = _rect_ring(lip_half_width, lip_half_depth, plate)
    lip_outer_top = _rect_ring(lip_half_width, lip_half_depth, lip_top)
    lip_inner_bottom = _rect_ring(lip_inner_half_width, lip_inner_half_depth, plate)
    lip_inner_top = _rect_ring(lip_inner_half_width, lip_inner_half_depth, lip_top)

    append_disk(facets, plate_bottom, (0.0, 0.0, 0.0), facing_up=False)
    _wall(facets, plate_bottom, plate_top)
    append_ring_band(facets, lip_outer_bottom, plate_top, facing_up=True)
    _wall(facets, lip_outer_bottom, lip_outer_top)
    append_ring_band(facets, lip_inner_top, lip_outer_top, facing_up=True)
    _wall(facets, lip_inner_bottom, lip_inner_top, reverse=True)
    append_disk(facets, lip_inner_bottom, (0.0, 0.0, plate), facing_up=True)
    return facets


def box_filename(request) -> str:
    return (
        f"box-{request.box_width:g}x{request.box_depth:g}x{request.box_height:g}"
        f"-w{request.wall:g}-{BRAND_SUFFIX}.stl"
    )


def lid_filename(request) -> str:
    return (
        f"box-lid-{request.box_width:g}x{request.box_depth:g}"
        f"-w{request.wall:g}-{BRAND_SUFFIX}.stl"
    )


def box_set_filename(request) -> str:
    return (
        f"box-set-{request.box_width:g}x{request.box_depth:g}x{request.box_height:g}"
        f"-{BRAND_SUFFIX}.zip"
    )


def generate_box(request) -> bytes:
    tag = build_box_tag(
        request.box_width, request.box_depth, request.box_height, request.wall, request.bottom
    )
    return write_binary_stl(tag, build_box_facets(request))


def generate_box_lid(request) -> bytes:
    tag = build_box_lid_tag(
        request.box_width, request.box_depth, request.wall,
        request.lid_thickness, request.lip_height, request.lid_clearance,
    )
    return write_binary_stl(tag, build_lid_facets(request))


def build_box_zip(request) -> bytes:
    files = (
        (box_filename(request), generate_box(request)),
        (lid_filename(request), generate_box_lid(request)),
        ("README.txt", ZIP_README.encode("utf-8")),
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for filename, contents in files:
            info = zipfile.ZipInfo(filename, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, contents)
    return output.getvalue()
