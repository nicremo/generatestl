from __future__ import annotations

import math

from app.gears.section import orient_bottom_clockwise
from app.schemas import RackRequest
from app.stl import Edge, Point2D, Triangle, extrude_binary_stl
from app.tag import build_rack_tag


def _rack_section(
    modulo: float,
    pressure_angle_degrees: float,
    teeth: int,
    body_height: float,
) -> tuple[dict[int, Point2D], list[Triangle], list[Edge]]:
    pitch = math.pi * modulo
    pressure_tangent = math.tan(math.radians(pressure_angle_degrees))
    root_width = math.pi * modulo / 2.0 + 2.5 * modulo * pressure_tangent
    flank_run = 2.25 * modulo * pressure_tangent
    tip_height = body_height + 2.25 * modulo

    vertices: dict[int, Point2D] = {}

    def vertex(point: Point2D) -> int:
        index = len(vertices)
        vertices[index] = point
        return index

    bottom: list[int] = []
    upper: list[int] = []
    for tooth in range(teeth):
        start = tooth * pitch
        end = start + root_width
        bottom.extend((vertex((start, 0.0)), vertex((end, 0.0))))
        upper.extend(
            (
                vertex((start, body_height)),
                vertex((start + flank_run, tip_height)),
                vertex((end - flank_run, tip_height)),
                vertex((end, body_height)),
            )
        )

    triangles: list[Triangle] = []
    bottom_index = 0
    upper_index = 0
    while bottom_index < len(bottom) - 1 or upper_index < len(upper) - 1:
        next_bottom_x = (
            vertices[bottom[bottom_index + 1]][0]
            if bottom_index < len(bottom) - 1
            else math.inf
        )
        next_upper_x = (
            vertices[upper[upper_index + 1]][0]
            if upper_index < len(upper) - 1
            else math.inf
        )
        if next_bottom_x <= next_upper_x:
            triangles.append(
                (bottom[bottom_index], bottom[bottom_index + 1], upper[upper_index])
            )
            bottom_index += 1
        else:
            triangles.append(
                (bottom[bottom_index], upper[upper_index + 1], upper[upper_index])
            )
            upper_index += 1

    orient_bottom_clockwise(vertices, triangles)
    loop = [*bottom, *reversed(upper)]
    boundary = [
        (vertex_index, loop[(index + 1) % len(loop)])
        for index, vertex_index in enumerate(loop)
    ]
    return vertices, triangles, boundary


def generate_rack(request: RackRequest) -> bytes:
    teeth = request.teeth
    vertices, triangles, boundary = _rack_section(
        request.modulo,
        request.ap,
        teeth,
        request.height,
    )
    tag = build_rack_tag(
        request.modulo,
        request.ap,
        teeth,
        request.height,
        request.width,
    )
    return extrude_binary_stl(
        vertices,
        triangles,
        boundary,
        request.width,
        tag,
    )
