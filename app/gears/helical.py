from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping, Sequence

from app.gears.holes import add_hole
from app.gears.section import ExternalSectionBuilder, orient_bottom_clockwise
from app.schemas import DblHelicalRequest, HelicalRequest
from app.stl import Edge, Facet, Point2D, Point3D, Triangle, normal, write_binary_stl
from app.tag import build_helical_tag


HelicalGearRequest = HelicalRequest | DblHelicalRequest


class _TwistSectionBuilder(ExternalSectionBuilder):
    def __init__(
        self,
        modulo: float,
        pressure_angle_degrees: float,
        teeth: int,
        profile_shift: float,
        *,
        transverse_modulo: float | None = None,
        transverse_pressure_angle_degrees: float | None = None,
    ) -> None:
        self.precise_vertices: dict[int, Point2D] = {}
        super().__init__(
            modulo,
            pressure_angle_degrees,
            teeth,
            profile_shift,
            transverse_modulo=transverse_modulo,
            transverse_pressure_angle_degrees=transverse_pressure_angle_degrees,
        )

    def vertex(self, x_value: float, y_value: float) -> int:
        index = super().vertex(x_value, y_value)
        self.precise_vertices.setdefault(index, (x_value, y_value))
        return index


def _hole_parameters(request: HelicalGearRequest) -> dict[str, float | None]:
    return {
        "square_radius": request.SqrCR,
        "hex_radius": request.HexCR,
        "circle_radius": request.CirCR,
        "keyway_bore": request.KwF_Bore,
        "keyway_width": request.KwF_Width,
        "keyway_bore_plus_depth": request.KwF_B_plus_kwD,
    }


def _build_section(
    request: HelicalGearRequest,
) -> tuple[
    Mapping[int, Point2D],
    Sequence[Triangle],
    Sequence[Edge],
    float,
    frozenset[int],
]:
    helix_angle = math.radians(request.ah)
    if request.HelicalSystem == "Normal":
        transverse_modulo = request.modulo / math.cos(helix_angle)
        transverse_pressure_angle = math.degrees(
            math.atan(math.tan(math.radians(request.ap)) / math.cos(helix_angle))
        )
    else:
        transverse_modulo = request.modulo
        transverse_pressure_angle = request.ap

    builder = _TwistSectionBuilder(
        modulo=request.modulo,
        pressure_angle_degrees=request.ap,
        teeth=request.z,
        profile_shift=request.x,
        transverse_modulo=transverse_modulo,
        transverse_pressure_angle_degrees=transverse_pressure_angle,
    )
    section = builder.build()
    hole_boundary = add_hole(
        section,
        builder,
        request.hole_type,
        **_hole_parameters(request),
    )
    orient_bottom_clockwise(section.vertices, section.triangles)
    boundary = [*section.outer_boundary, *hole_boundary]
    # the bore must stay a straight prism: its contour vertices are excluded
    # from the per-layer twist so a straight shaft fits through helical gears
    hole_indices = frozenset(
        index for edge in hole_boundary for index in edge
    )
    return (
        builder.precise_vertices,
        section.triangles,
        boundary,
        transverse_modulo,
        hole_indices,
    )


def _rotated_layers(
    vertices: Mapping[int, Point2D],
    z_values: Sequence[float],
    angle_at_z: Callable[[float], float],
    fixed_indices: frozenset[int] = frozenset(),
) -> list[dict[int, Point3D]]:
    layers: list[dict[int, Point3D]] = []
    for z_value in z_values:
        angle = angle_at_z(z_value)
        cosine = math.cos(angle)
        sine = math.sin(angle)
        layer = {
            index: (
                (x_value, y_value, z_value)
                if index in fixed_indices
                else (
                    x_value * cosine - y_value * sine,
                    x_value * sine + y_value * cosine,
                    z_value,
                )
            )
            for index, (x_value, y_value) in vertices.items()
        }
        layers.append(layer)
    return layers


def _twisted_facets(
    vertices: Mapping[int, Point2D],
    triangles: Sequence[Triangle],
    boundary: Iterable[Edge],
    z_values: Sequence[float],
    angle_at_z: Callable[[float], float],
    fixed_indices: frozenset[int] = frozenset(),
) -> list[Facet]:
    layers = _rotated_layers(vertices, z_values, angle_at_z, fixed_indices)
    facets: list[Facet] = []
    bottom = layers[0]
    top = layers[-1]

    for first_index, second_index, third_index in triangles:
        bottom_first = bottom[first_index]
        bottom_second = bottom[second_index]
        bottom_third = bottom[third_index]
        facets.append(
            (
                normal(bottom_first, bottom_second, bottom_third),
                bottom_first,
                bottom_second,
                bottom_third,
                0,
            )
        )

        top_first = top[first_index]
        top_second = top[second_index]
        top_third = top[third_index]
        facets.append(
            (
                normal(top_first, top_third, top_second),
                top_first,
                top_third,
                top_second,
                0,
            )
        )

    boundary_edges = tuple(boundary)
    for lower, upper in zip(layers[:-1], layers[1:], strict=True):
        for first_index, second_index in boundary_edges:
            lower_first = lower[first_index]
            lower_second = lower[second_index]
            upper_second = upper[second_index]
            upper_first = upper[first_index]
            facets.append(
                (
                    normal(lower_first, lower_second, upper_first),
                    lower_first,
                    lower_second,
                    upper_first,
                    0,
                )
            )
            facets.append(
                (
                    normal(lower_second, upper_second, upper_first),
                    lower_second,
                    upper_second,
                    upper_first,
                    0,
                )
            )
    return facets


def _generate_helical(
    request: HelicalGearRequest,
    *,
    segment_count: int,
    double: bool,
) -> bytes:
    vertices, triangles, boundary, transverse_modulo, hole_indices = _build_section(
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
        hole_indices,
    )
    tag = build_helical_tag(
        request.modulo,
        request.ap,
        request.z,
        request.ah,
        request.height,
        request.hole_type,
        normal_system=request.HelicalSystem == "Normal",
        clockwise=not request.CBClockWise,
        double=double,
        **_hole_parameters(request),
    )
    return write_binary_stl(tag, facets)


def generate_helical(request: HelicalRequest) -> bytes:
    return _generate_helical(request, segment_count=6, double=False)
