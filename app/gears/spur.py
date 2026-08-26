from __future__ import annotations

from app.gears.holes import add_hole
from app.gears.section import ExternalSectionBuilder, orient_bottom_clockwise
from app.schemas import SpurRequest
from app.stl import extrude_binary_stl
from app.tag import build_spur_tag


def generate_spur(request: SpurRequest) -> bytes:
    builder = ExternalSectionBuilder(
        modulo=request.modulo,
        pressure_angle_degrees=request.ap,
        teeth=request.z,
        profile_shift=request.x,
    )
    section = builder.build()
    hole_boundary = add_hole(
        section,
        builder,
        request.hole_type,
        square_radius=request.SqrCR,
        hex_radius=request.HexCR,
        circle_radius=request.CirCR,
        keyway_bore=request.KwF_Bore,
        keyway_width=request.KwF_Width,
        keyway_bore_plus_depth=request.KwF_B_plus_kwD,
    )
    orient_bottom_clockwise(section.vertices, section.triangles)
    boundary = [*section.outer_boundary, *hole_boundary]
    tag = build_spur_tag(
        request.modulo,
        request.ap,
        request.z,
        request.height,
        request.hole_type,
        square_radius=request.SqrCR,
        hex_radius=request.HexCR,
        circle_radius=request.CirCR,
        keyway_bore=request.KwF_Bore,
        keyway_width=request.KwF_Width,
        keyway_bore_plus_depth=request.KwF_B_plus_kwD,
    )
    return extrude_binary_stl(
        section.vertices,
        section.triangles,
        boundary,
        request.height,
        tag,
    )
