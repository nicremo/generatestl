from __future__ import annotations

import io
import math
import zipfile
from collections.abc import Sequence

from app.schemas import BevelRequest
from app.stl import Facet, Point3D, normal, write_binary_stl
from app.tag import build_bevel_tag


_INNER_SCALE = 2.0 / 3.0


def _linear_correction(
    sine_pitch_angle: float,
    intercept: float,
    slope: float,
) -> float:
    return intercept + slope * sine_pitch_angle


def _mesh_offsets(
    modulo: float,
    pitch_radius: float,
    root_radius: float,
    pitch_angle: float,
) -> tuple[float, float, float, float]:
    sine = math.sin(pitch_angle)
    cosine = math.cos(pitch_angle)
    apex_radial_correction = modulo * _linear_correction(
        sine,
        0.009420727291620468,
        -0.03412540176144545,
    )
    axial_correction = modulo * _linear_correction(
        sine,
        0.015338727350388659,
        0.021024693510439327,
    )
    radial_offset = pitch_radius * (1.0 - cosine) + apex_radial_correction
    axial_offset = -root_radius * sine + axial_correction
    cone_distance = pitch_radius / sine
    apex_z = (
        sine * (pitch_radius - root_radius)
        + cosine * cone_distance
        + axial_correction
    )
    return radial_offset, axial_offset, apex_radial_correction, apex_z


def _involute(value: float) -> float:
    return math.tan(value) - value


def _tooth_polygon(
    modulo: float,
    pressure_angle_degrees: float,
    teeth: int,
    pitch_angle: float,
    radial_offset: float,
    axial_offset: float,
) -> list[tuple[float, float, float]]:
    pressure_angle = math.radians(pressure_angle_degrees)
    pitch_radius = modulo * teeth / 2.0
    base_radius = pitch_radius * math.cos(pressure_angle)
    tip_radius = pitch_radius + modulo
    sine = math.sin(pitch_angle)
    cosine = math.cos(pitch_angle)

    def flank_angle(radius: float) -> float:
        return (
            math.pi / (2.0 * teeth)
            + _involute(pressure_angle)
            - _involute(math.acos(base_radius / radius))
        )

    radii = [
        math.sqrt(
            base_radius * base_radius
            + index * (tip_radius * tip_radius - base_radius * base_radius) / 9.0
        )
        for index in range(10)
    ]
    flank = [
        (
            radius * math.cos(flank_angle(radius)),
            radius * math.sin(flank_angle(radius)),
        )
        for radius in radii
    ]

    base_x, base_y = flank[0]
    clip_scale = -axial_offset / (sine * base_x)
    clipped = (clip_scale * base_x, clip_scale * base_y)

    tip_angle = flank_angle(tip_radius)
    tip_interior = [
        (
            tip_radius * math.cos(-tip_angle + index * 2.0 * tip_angle / 9.0),
            tip_radius * math.sin(-tip_angle + index * 2.0 * tip_angle / 9.0),
        )
        for index in range(1, 9)
    ]
    planar = [
        (clipped[0], -clipped[1]),
        *((x_value, -y_value) for x_value, y_value in flank),
        *tip_interior,
        *reversed(flank),
        clipped,
    ]
    return [
        (
            radial_offset + cosine * x_value,
            y_value,
            axial_offset + sine * x_value,
        )
        for x_value, y_value in planar
    ]


def _global_point(
    local_point: tuple[float, float, float],
    center_angle: float,
) -> Point3D:
    radial, tangent, z_value = local_point
    cosine = math.cos(center_angle)
    sine = math.sin(center_angle)
    return (
        radial * cosine - tangent * sine,
        radial * sine + tangent * cosine,
        z_value,
    )


def _inner_point(
    point: tuple[float, float, float],
    apex_radial: float,
    apex_z: float,
) -> tuple[float, float, float]:
    radial, tangent, z_value = point
    return (
        apex_radial + _INNER_SCALE * (radial - apex_radial),
        _INNER_SCALE * tangent,
        apex_z + _INNER_SCALE * (z_value - apex_z),
    )


def _append_facet(
    facets: list[Facet],
    first: Point3D,
    second: Point3D,
    third: Point3D,
) -> None:
    facets.append((normal(first, second, third), first, second, third, 0))


def _append_cap(
    facets: list[Facet],
    polygon: Sequence[Point3D],
    *,
    reverse: bool,
) -> None:
    anchor = polygon[0]
    for index in range(1, len(polygon) - 1):
        second = polygon[index]
        third = polygon[index + 1]
        if reverse:
            second, third = third, second
        _append_facet(facets, anchor, second, third)


def _append_tooth_walls(
    facets: list[Facet],
    outer: Sequence[Point3D],
    inner: Sequence[Point3D],
) -> None:
    for index in range(len(outer) - 1):
        next_index = index + 1
        _append_facet(facets, outer[index], outer[next_index], inner[index])
        _append_facet(
            facets,
            outer[next_index],
            inner[next_index],
            inner[index],
        )


def _polar(radius: float, angle: float, z_value: float) -> Point3D:
    return (radius * math.cos(angle), radius * math.sin(angle), z_value)


def _append_hub_sector(
    facets: list[Facet],
    *,
    outer_left: Point3D,
    outer_right: Point3D,
    inner_left: Point3D,
    inner_right: Point3D,
    tooth_center: float,
    pitch: float,
    gap_radius: float,
    hub_radius: float,
    hub_top_low_z: float,
    hub_top_z: float,
    include_hub_caps: bool = True,
) -> tuple[list[Point3D], list[Point3D]]:
    current_bottom = _polar(hub_radius, tooth_center, 0.0)
    next_bottom = _polar(hub_radius, tooth_center + pitch, 0.0)
    current_top = _polar(hub_radius, tooth_center, hub_top_low_z)
    next_top = _polar(hub_radius, tooth_center + pitch, hub_top_z)

    def near_center(angle: float) -> float:
        return tooth_center + (angle - tooth_center + math.pi) % (2.0 * math.pi) - math.pi

    outer_right_angle = near_center(math.atan2(outer_right[1], outer_right[0]))
    next_outer_left_angle = (
        near_center(math.atan2(outer_left[1], outer_left[0])) + pitch
    )
    inner_right_angle = near_center(math.atan2(inner_right[1], inner_right[0]))
    next_inner_left_angle = (
        near_center(math.atan2(inner_left[1], inner_left[0])) + pitch
    )
    inner_radius = math.hypot(inner_right[0], inner_right[1])

    outer_gap = [
        _polar(
            gap_radius,
            outer_right_angle
            + index * (next_outer_left_angle - outer_right_angle) / 9.0,
            0.0,
        )
        for index in range(1, 9)
    ]
    inner_gap = [
        _polar(
            inner_radius,
            inner_right_angle
            + index * (next_inner_left_angle - inner_right_angle) / 9.0,
            hub_top_z,
        )
        for index in range(1, 9)
    ]

    outer_path = [outer_right, *outer_gap, outer_left]
    outer_path[-1] = _polar(
        math.hypot(outer_left[0], outer_left[1]),
        next_outer_left_angle,
        0.0,
    )
    outer_cap_end = _polar(gap_radius, next_outer_left_angle, 0.0)
    inner_path = [inner_right, *inner_gap, inner_left]
    inner_path[-1] = _polar(inner_radius, next_inner_left_angle, hub_top_z)

    if include_hub_caps:
        _append_facet(facets, outer_right, outer_left, current_bottom)
        _append_facet(facets, inner_right, current_top, inner_left)
        _append_facet(facets, next_bottom, outer_cap_end, current_bottom)
        _append_facet(facets, inner_path[-1], next_top, current_top)

    for index in range(len(outer_path) - 1):
        outer_first = outer_path[index]
        outer_second = outer_path[index + 1]
        outer_cap_second = (
            outer_cap_end if index == len(outer_path) - 2 else outer_second
        )
        inner_first = inner_path[index]
        inner_second = inner_path[index + 1]
        if include_hub_caps:
            _append_facet(facets, outer_cap_second, outer_first, current_bottom)
            _append_facet(facets, inner_first, inner_second, current_top)
        _append_facet(facets, inner_first, outer_first, inner_second)
        _append_facet(facets, outer_first, outer_second, inner_second)

    return outer_path, inner_path


def _angle(point: Point3D) -> float:
    result = math.atan2(point[1], point[0])
    return result if result >= 0.0 else result + 2.0 * math.pi


def _sorted_loop(points: Sequence[Point3D]) -> list[Point3D]:
    return sorted(points, key=_angle)


def _append_annulus(
    facets: list[Facet],
    inner_loop: Sequence[Point3D],
    outer_loop: Sequence[Point3D],
    *,
    reverse: bool,
) -> None:
    inner = _sorted_loop(inner_loop)
    outer = _sorted_loop(outer_loop)
    inner_angles = [_angle(point) for point in inner]
    outer_angles = [_angle(point) for point in outer]
    inner_angles.append(inner_angles[0] + 2.0 * math.pi)
    outer_angles.append(outer_angles[0] + 2.0 * math.pi)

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
            first = inner[inner_index]
            second = outer[outer_index]
            third = outer[next_outer_index]
            outer_index = next_outer_index
            outer_steps += 1
        else:
            next_inner_index = (inner_index + 1) % len(inner)
            first = inner[inner_index]
            second = inner[next_inner_index]
            third = outer[outer_index]
            inner_index = next_inner_index
            inner_steps += 1
        if reverse:
            second, third = third, second
        _append_facet(facets, first, second, third)


def _hole_profile(
    hole_type: str,
    *,
    square_radius: float | None,
    hex_radius: float | None,
    circle_radius: float | None,
    keyway_bore: float | None,
    keyway_width: float | None,
    keyway_bore_plus_depth: float | None,
) -> list[tuple[float, float]]:
    if hole_type == "SQR" and square_radius is not None:
        return [
            (
                square_radius * math.cos(index * math.pi / 2.0),
                square_radius * math.sin(index * math.pi / 2.0),
            )
            for index in range(4)
        ]
    if hole_type == "HEX" and hex_radius is not None:
        return [
            (
                hex_radius * math.cos(index * math.pi / 3.0),
                hex_radius * math.sin(index * math.pi / 3.0),
            )
            for index in range(6)
        ]
    if hole_type == "CIR" and circle_radius is not None:
        step = 2.0 * math.pi / 300.0
        return [
            (
                circle_radius * math.cos((index + 0.5) * step),
                circle_radius * math.sin((index + 0.5) * step),
            )
            for index in range(300)
        ]
    if (
        hole_type == "KW"
        and keyway_bore is not None
        and keyway_width is not None
        and keyway_bore_plus_depth is not None
    ):
        radius = keyway_bore / 2.0
        start_degrees = math.degrees(math.asin((keyway_width / 2.0) / radius))
        first_grid_index = math.ceil(start_degrees / 1.8)
        last_grid_index = math.floor((360.0 - start_degrees) / 1.8)

        def circle_point(angle_degrees: float) -> tuple[float, float]:
            angle = math.radians(angle_degrees)
            return radius * math.cos(angle), radius * math.sin(angle)

        points = [circle_point(start_degrees)]
        points.extend(
            circle_point(index * 1.8)
            for index in range(first_grid_index, last_grid_index + 1)
        )
        points.append(circle_point(360.0 - start_degrees))
        outer_x = keyway_bore_plus_depth - radius
        points.append((outer_x, -keyway_width / 2.0))
        points.append((outer_x, keyway_width / 2.0))
        return points
    raise ValueError(f"Incomplete hole parameters for {hole_type}")


def _append_hole_region(
    facets: list[Facet],
    *,
    hole_profile: Sequence[tuple[float, float]],
    hub_radius: float,
    hub_top_z: float,
    teeth: int,
) -> None:
    pitch = 2.0 * math.pi / teeth
    bottom_hub = [
        _polar(hub_radius, (index + 1) * pitch, 0.0)
        for index in range(teeth)
    ]
    top_hub = [
        _polar(hub_radius, (index + 1) * pitch, hub_top_z)
        for index in range(teeth)
    ]
    bottom_hole = [(x_value, y_value, 0.0) for x_value, y_value in hole_profile]
    top_hole = [
        (x_value, y_value, hub_top_z) for x_value, y_value in hole_profile
    ]

    _append_annulus(facets, bottom_hole, bottom_hub, reverse=True)
    _append_annulus(facets, top_hole, top_hub, reverse=False)

    sorted_bottom = _sorted_loop(bottom_hole)
    sorted_top = _sorted_loop(top_hole)
    for index, bottom_current in enumerate(sorted_bottom):
        next_index = (index + 1) % len(sorted_bottom)
        bottom_next = sorted_bottom[next_index]
        top_current = sorted_top[index]
        top_next = sorted_top[next_index]
        _append_facet(facets, bottom_current, top_current, bottom_next)
        _append_facet(facets, bottom_next, top_current, top_next)


def _build_gear(
    modulo: float,
    pressure_angle_degrees: float,
    teeth: int,
    mate_teeth: int,
    hole_type: str,
    *,
    square_radius: float | None = None,
    hex_radius: float | None = None,
    circle_radius: float | None = None,
    keyway_bore: float | None = None,
    keyway_width: float | None = None,
    keyway_bore_plus_depth: float | None = None,
) -> bytes:
    pitch_angle = math.atan(teeth / mate_teeth)
    pitch_radius = modulo * teeth / 2.0
    root_radius = pitch_radius - 1.25 * modulo
    radial_offset, axial_offset, apex_radial, apex_z = _mesh_offsets(
        modulo,
        pitch_radius,
        root_radius,
        pitch_angle,
    )
    outer_local = _tooth_polygon(
        modulo,
        pressure_angle_degrees,
        teeth,
        pitch_angle,
        radial_offset,
        axial_offset,
    )
    inner_local = [
        _inner_point(point, apex_radial, apex_z) for point in outer_local
    ]

    outer_root_radius = math.hypot(outer_local[0][0], outer_local[0][1])
    sine = math.sin(pitch_angle)
    gap_radius = outer_root_radius + modulo * _linear_correction(
        sine,
        0.0009678924253613275,
        0.002042450122789503,
    )
    inner_root_radius = math.hypot(inner_local[0][0], inner_local[0][1])
    hub_radius = inner_root_radius - 0.5
    hub_top_z = inner_local[0][2]
    hub_top_low_z = hub_top_z - modulo * _linear_correction(
        sine,
        0.005112886428833008,
        0.007008397491505679,
    )

    facets: list[Facet] = []
    outer_root_loop: list[Point3D] = []
    inner_root_loop: list[Point3D] = []
    pitch = 2.0 * math.pi / teeth
    for tooth_index in range(teeth):
        center = (tooth_index + 1) * pitch
        outer = [_global_point(point, center) for point in outer_local]
        inner = [_global_point(point, center) for point in inner_local]

        _append_cap(facets, outer, reverse=True)
        _append_cap(facets, inner, reverse=False)
        _append_tooth_walls(facets, outer, inner)
        outer_root, inner_root = _append_hub_sector(
            facets,
            outer_left=outer[0],
            outer_right=outer[-1],
            inner_left=inner[0],
            inner_right=inner[-1],
            tooth_center=center,
            pitch=pitch,
            gap_radius=gap_radius,
            hub_radius=hub_radius,
            hub_top_low_z=hub_top_low_z,
            hub_top_z=hub_top_z,
            include_hub_caps=hole_type != "None",
        )
        outer_root_loop.extend(outer_root)
        inner_root_loop.extend(inner_root)

    if hole_type == "None":
        bottom_center = (0.0, 0.0, 0.0)
        top_center = (0.0, 0.0, hub_top_low_z)
        for index, outer_current in enumerate(outer_root_loop):
            outer_next = outer_root_loop[(index + 1) % len(outer_root_loop)]
            inner_current = inner_root_loop[index]
            inner_next = inner_root_loop[(index + 1) % len(inner_root_loop)]
            _append_facet(facets, bottom_center, outer_next, outer_current)
            _append_facet(facets, top_center, inner_current, inner_next)
    elif hole_type != "Hollow":
        profile = _hole_profile(
            hole_type,
            square_radius=square_radius,
            hex_radius=hex_radius,
            circle_radius=circle_radius,
            keyway_bore=keyway_bore,
            keyway_width=keyway_width,
            keyway_bore_plus_depth=keyway_bore_plus_depth,
        )
        _append_hole_region(
            facets,
            hole_profile=profile,
            hub_radius=hub_radius,
            hub_top_z=hub_top_z,
            teeth=teeth,
        )

    tag = build_bevel_tag(
        modulo,
        teeth,
        mate_teeth,
        pressure_angle_degrees,
        hole_type,
        square_radius=square_radius,
        hex_radius=hex_radius,
        circle_radius=circle_radius,
        keyway_bore=keyway_bore,
        keyway_width=keyway_width,
        keyway_bore_plus_depth=keyway_bore_plus_depth,
    )
    return write_binary_stl(tag, facets)


def generate_bevel(request: BevelRequest) -> tuple[bytes, bytes]:

    wheel = _build_gear(
        request.modulo,
        request.ap,
        request.z,
        request.z2,
        request.wheel_hole_type,
        square_radius=request.wheel_SqrCR,
        hex_radius=request.wheel_HexCR,
        circle_radius=request.wheel_CirCR,
        keyway_bore=request.wheel_KwF_Bore,
        keyway_width=request.wheel_KwF_Width,
        keyway_bore_plus_depth=request.wheel_KwF_B_plus_kwD,
    )
    pinion = _build_gear(
        request.modulo,
        request.ap,
        request.z2,
        request.z,
        request.pinion_hole_type,
        square_radius=request.pinion_SqrCR,
        hex_radius=request.pinion_HexCR,
        circle_radius=request.pinion_CirCR,
        keyway_bore=request.pinion_KwF_Bore,
        keyway_width=request.pinion_KwF_Width,
        keyway_bore_plus_depth=request.pinion_KwF_B_plus_kwD,
    )
    return wheel, pinion


BRAND_SUFFIX = "generatestl.com"
ZIP_README = (
    "This was generated with generatestl.com or stlgenerators.com - "
    "see our GitHub and enjoy!\n"
    "GitHub: <link coming soon>\n"
)


def build_bevel_zip(
    wheel: bytes,
    pinion: bytes,
    *,
    modulo: float,
    pressure_angle: float,
    wheel_teeth: int,
    pinion_teeth: int,
) -> bytes:
    module_label = f"{modulo:g}"
    pressure_label = f"{pressure_angle:g}"
    files = (
        (f"wheel-m{module_label}-z{wheel_teeth}-ap{pressure_label}-{BRAND_SUFFIX}.stl", wheel),
        (f"pinion-m{module_label}-z{pinion_teeth}-ap{pressure_label}-{BRAND_SUFFIX}.stl", pinion),
        ("README.txt", ZIP_README.encode("utf-8")),
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for filename, contents in files:
            info = zipfile.ZipInfo(filename, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, contents)
    return output.getvalue()


__all__ = ["build_bevel_zip", "generate_bevel"]
