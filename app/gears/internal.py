from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from app.gears.helical import _twisted_facets
from app.gears.section import involute, orient_bottom_clockwise
from app.schemas import IntDblHelicalRequest, IntHelicalRequest, IntSpurRequest
from app.stl import Edge, Point2D, Triangle, extrude_binary_stl, write_binary_stl
from app.tag import build_internal_tag


InternalRequest = IntSpurRequest | IntHelicalRequest | IntDblHelicalRequest


def _angle(point: Point2D) -> float:
    angle = math.atan2(point[1], point[0])
    return angle if angle >= 0.0 else angle + 2.0 * math.pi


def _triangulate_annulus(
    vertices: Mapping[int, Point2D],
    inner_loop: Sequence[int],
    outer_loop: Sequence[int],
) -> list[Triangle]:
    inner = sorted(inner_loop, key=lambda index: _angle(vertices[index]))
    outer = sorted(outer_loop, key=lambda index: _angle(vertices[index]))
    inner_angles = [_angle(vertices[index]) for index in inner]
    outer_angles = [_angle(vertices[index]) for index in outer]
    inner_angles.append(inner_angles[0] + 2.0 * math.pi)
    outer_angles.append(outer_angles[0] + 2.0 * math.pi)

    triangles: list[Triangle] = []
    inner_index = 0
    outer_index = 0
    inner_steps = 0
    outer_steps = 0
    while inner_steps < len(inner) or outer_steps < len(outer):
        next_inner_angle = (
            inner_angles[inner_index + 1]
            if inner_steps < len(inner)
            else math.inf
        )
        next_outer_angle = (
            outer_angles[outer_index + 1]
            if outer_steps < len(outer)
            else math.inf
        )
        if next_outer_angle <= next_inner_angle:
            next_outer_index = (outer_index + 1) % len(outer)
            triangles.append(
                (inner[inner_index], outer[outer_index], outer[next_outer_index])
            )
            outer_index = next_outer_index
            outer_steps += 1
        else:
            next_inner_index = (inner_index + 1) % len(inner)
            triangles.append(
                (inner[inner_index], inner[next_inner_index], outer[outer_index])
            )
            inner_index = next_inner_index
            inner_steps += 1
    return triangles


def _build_internal_section(
    request: InternalRequest,
) -> tuple[dict[int, Point2D], list[Triangle], list[Edge], float]:
    helix_angle = math.radians(getattr(request, "ah", 0.0))
    normal_system = getattr(request, "HelicalSystem", "Radial") == "Normal"
    if normal_system:
        transverse_modulo = request.modulo / math.cos(helix_angle)
        transverse_pressure_angle = math.atan(
            math.tan(math.radians(request.ap)) / math.cos(helix_angle)
        )
    else:
        transverse_modulo = request.modulo
        transverse_pressure_angle = math.radians(request.ap)

    teeth = request.z
    pitch = 2.0 * math.pi / teeth
    pitch_radius = transverse_modulo * teeth / 2.0
    inner_tip_radius = (
        pitch_radius - 1.25 * request.modulo + request.x * request.modulo
    )
    gap_radius = pitch_radius + request.modulo + request.x * request.modulo
    base_radius = pitch_radius * math.cos(transverse_pressure_angle)
    outer_radius = request.outDiam / 2.0
    shifted_half_width = (
        math.pi / (2.0 * teeth)
        + 2.0
        * request.x
        * math.tan(transverse_pressure_angle)
        / teeth
    )

    def external_half_width(radius: float) -> float:
        width = shifted_half_width + involute(transverse_pressure_angle)
        if radius > base_radius:
            radius_angle = math.acos(min(base_radius / radius, 1.0))
            width -= involute(radius_angle)
        return width

    def internal_half_width(radius: float) -> float:
        return pitch / 2.0 - external_half_width(radius)

    base_half_width = internal_half_width(base_radius)
    gap_half_width = internal_half_width(gap_radius)
    gap_width = pitch - 2.0 * gap_half_width
    ring_radii = [
        math.sqrt(
            base_radius**2
            + index * (gap_radius**2 - base_radius**2) / 9.0
        )
        for index in range(1, 9)
    ]

    vertices: dict[int, Point2D] = {}

    def polar_vertex(radius: float, angle: float) -> int:
        index = len(vertices)
        vertices[index] = (radius * math.cos(angle), radius * math.sin(angle))
        return index

    inner_loop: list[int] = []
    for tooth in range(teeth):
        center = tooth * pitch
        next_center = center + pitch
        tip_offsets = [
            (2 * index - 9) * base_half_width / 9.0 for index in range(10)
        ]
        inner_loop.extend(
            polar_vertex(inner_tip_radius, center + offset)
            for offset in tip_offsets
        )
        inner_loop.append(polar_vertex(base_radius, center + base_half_width))
        inner_loop.extend(
            polar_vertex(radius, center + internal_half_width(radius))
            for radius in ring_radii
        )
        inner_loop.append(polar_vertex(gap_radius, center + gap_half_width))
        inner_loop.extend(
            polar_vertex(
                gap_radius,
                center + gap_half_width + index * gap_width / 9.0,
            )
            for index in range(1, 10)
        )
        inner_loop.extend(
            polar_vertex(radius, next_center - internal_half_width(radius))
            for radius in reversed(ring_radii)
        )
        inner_loop.append(
            polar_vertex(base_radius, next_center - base_half_width)
        )

    outer_count = 19 * teeth
    outer_start = -gap_half_width
    outer_loop = [
        polar_vertex(outer_radius, outer_start + index * 2.0 * math.pi / outer_count)
        for index in range(outer_count)
    ]

    triangles = _triangulate_annulus(vertices, inner_loop, outer_loop)
    orient_bottom_clockwise(vertices, triangles)
    sorted_inner = sorted(inner_loop, key=lambda index: _angle(vertices[index]))
    sorted_outer = sorted(outer_loop, key=lambda index: _angle(vertices[index]))
    boundary = [
        (vertex, sorted_outer[(index + 1) % len(sorted_outer)])
        for index, vertex in enumerate(sorted_outer)
    ]
    boundary.extend(
        (sorted_inner[(index + 1) % len(sorted_inner)], vertex)
        for index, vertex in enumerate(sorted_inner)
    )
    return vertices, triangles, boundary, transverse_modulo


def generate_intspur(request: IntSpurRequest) -> bytes:
    vertices, triangles, boundary, _ = _build_internal_section(request)
    tag = build_internal_tag(
        "ISG",
        request.modulo,
        request.ap,
        request.z,
        request.height,
        request.outDiam,
    )
    return extrude_binary_stl(
        vertices,
        triangles,
        boundary,
        request.height,
        tag,
    )


def _generate_twisted_internal(
    request: IntHelicalRequest | IntDblHelicalRequest,
    *,
    segment_count: int,
    double: bool,
) -> bytes:
    vertices, triangles, boundary, transverse_modulo = _build_internal_section(
        request
    )
    height = request.height
    z_values = [height * index / segment_count for index in range(segment_count + 1)]
    rotation_rate = (
        2.0 * math.tan(math.radians(request.ah))
        / (transverse_modulo * request.z)
    )
    rotation_direction = 1.0 if request.CBClockWise else -1.0
    if double:
        angle_at_z = lambda z_value: (
            rotation_direction * rotation_rate * abs(z_value - height / 2.0)
        )
    else:
        angle_at_z = lambda z_value: rotation_direction * rotation_rate * z_value

    facets = _twisted_facets(
        vertices,
        triangles,
        boundary,
        z_values,
        angle_at_z,
    )
    tag = build_internal_tag(
        "IDH" if double else "IHG",
        request.modulo,
        request.ap,
        request.z,
        request.height,
        request.outDiam,
        helix_angle=request.ah,
        normal_system=request.HelicalSystem == "Normal",
        clockwise=not request.CBClockWise,
        double=double,
    )
    return write_binary_stl(tag, facets)


def generate_inthelical(request: IntHelicalRequest) -> bytes:
    return _generate_twisted_internal(request, segment_count=6, double=False)


def generate_intdblhelical(request: IntDblHelicalRequest) -> bytes:
    return _generate_twisted_internal(request, segment_count=12, double=True)
