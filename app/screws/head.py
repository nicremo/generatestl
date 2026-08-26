from __future__ import annotations

import math
from collections.abc import Sequence

from app.screws.geometry import (
    append_disk,
    append_ring_band,
    append_wall_grid,
)
from app.stl import Facet, Point3D


HEAD_KINDS = ("none", "hex", "socket", "button", "pan", "cheese", "flat")
DRIVE_KINDS = ("none", "hex", "torx")

HEX_CORNER_TRIM = 0.99
PAN_FACE_SHARE = 0.7
PAN_CROWN_SHARE = 0.55
TORX_INNER_RATIO = 0.73


def polygon_radius(angle: float, across_flats: float, corners: int) -> float:
    step = math.pi / corners
    local = math.fmod(angle + step, 2.0 * step) - step
    return (across_flats / 2.0) / math.cos(local)


def hex_clip_radius(across_flats: float) -> float:
    return HEX_CORNER_TRIM * across_flats / math.sqrt(3.0)


def hex_chamfer(across_flats: float) -> float:
    return across_flats * (2.0 / math.sqrt(3.0) - 1.0) / 1.8


def drive_outline_radius(drive: str, size: float, angle: float) -> float:
    if drive == "hex":
        return polygon_radius(angle, size, 6)
    inner = TORX_INNER_RATIO * size
    return (size + inner) / 4.0 + (size - inner) / 4.0 * math.cos(6.0 * angle)


def drive_outline_max(drive: str, size: float) -> float:
    if drive == "hex":
        return size / math.sqrt(3.0)
    return size / 2.0


def _station_angles(count: int) -> list[float]:
    return [2.0 * math.pi * index / count for index in range(count)]


def _ring(
    stations: Sequence[tuple[float, float]],
    radii: Sequence[float],
    height: float,
) -> list[Point3D]:
    return [
        (radius * cosine, radius * sine, height)
        for (cosine, sine), radius in zip(stations, radii, strict=True)
    ]


def _append_flat_face(
    facets: list[Facet],
    stations: Sequence[tuple[float, float]],
    outer_ring: Sequence[Point3D],
    drive: str,
    drive_size: float,
    drive_depth: float,
) -> None:
    count = len(stations)
    if drive == "none":
        append_disk(facets, outer_ring, (0.0, 0.0, outer_ring[0][2]), facing_up=False)
        return
    angles = _station_angles(count)
    rim_radii = [drive_outline_radius(drive, drive_size, angle) for angle in angles]
    rim = _ring(stations, rim_radii, outer_ring[0][2])
    append_ring_band(facets, rim, outer_ring, facing_up=False)
    floor_ring = _ring(stations, rim_radii, outer_ring[0][2] + drive_depth)
    append_wall_grid(
        facets, [[rim[index], floor_ring[index]] for index in range(count)], reverse=True
    )
    append_disk(facets, floor_ring, (0.0, 0.0, floor_ring[0][2]), facing_up=False)


def build_head(
    kind: str,
    stations: Sequence[tuple[float, float]],
    shank_radius: float,
    head_diameter: float,
    head_height: float,
    drive: str,
    drive_size: float,
    drive_depth: float,
) -> tuple[list[Facet], float, list[Point3D]]:
    count = len(stations)
    angles = _station_angles(count)
    facets: list[Facet] = []

    if kind == "flat":
        face_radius = head_diameter / 2.0
        junction = face_radius - shank_radius
        face_ring = _ring(stations, [face_radius] * count, 0.0)
        shank_ring = _ring(stations, [shank_radius] * count, junction)
        append_wall_grid(
            facets, [[face_ring[index], shank_ring[index]] for index in range(count)]
        )
        _append_flat_face(facets, stations, face_ring, drive, drive_size, drive_depth)
        return facets, junction, shank_ring

    if kind == "hex":
        clip = hex_clip_radius(head_diameter)
        chamfer = hex_chamfer(head_diameter)
        chamfer_height = min(chamfer * math.tan(math.radians(30.0)), head_height / 2.0)
        outline = [
            min(polygon_radius(angle, head_diameter, 6), clip) for angle in angles
        ]
        base_radii = [min(radius, clip - chamfer) for radius in outline]
        base_ring = _ring(stations, base_radii, 0.0)
        middle_ring = _ring(stations, outline, chamfer_height)
        top_ring = _ring(stations, outline, head_height)
        append_wall_grid(
            facets,
            [
                [base_ring[index], middle_ring[index], top_ring[index]]
                for index in range(count)
            ],
        )
        _append_flat_face(facets, stations, base_ring, drive, drive_size, drive_depth)
    elif kind in ("socket", "cheese"):
        radius = head_diameter / 2.0
        bottom_ring = _ring(stations, [radius] * count, 0.0)
        top_ring = _ring(stations, [radius] * count, head_height)
        append_wall_grid(
            facets, [[bottom_ring[index], top_ring[index]] for index in range(count)]
        )
        _append_flat_face(facets, stations, bottom_ring, drive, drive_size, drive_depth)
    elif kind == "pan":
        radius = head_diameter / 2.0
        flat_radius = PAN_FACE_SHARE * radius
        crown = PAN_CROWN_SHARE * head_height
        samples = 6
        profile: list[tuple[float, float]] = []
        for index in range(samples + 1):
            t = index / samples
            profile.append(
                (
                    flat_radius + (radius - flat_radius) * math.sin(t * math.pi / 2.0),
                    crown * (1.0 - math.cos(t * math.pi / 2.0)),
                )
            )
        profile.append((radius, head_height))
        columns = [
            [
                (row_radius * cosine, row_radius * sine, row_height)
                for row_radius, row_height in profile
            ]
            for cosine, sine in stations
        ]
        append_wall_grid(facets, columns)
        top_ring = [column[-1] for column in columns]
        face_ring = [column[0] for column in columns]
        _append_flat_face(facets, stations, face_ring, drive, drive_size, drive_depth)
    elif kind == "button":
        radius = head_diameter / 2.0
        if drive == "none":
            flat_radius = 0.35 * radius
        else:
            flat_radius = min(
                max(drive_outline_max(drive, drive_size) + 0.6, 0.35 * radius),
                0.8 * radius,
            )
        center = (radius * radius + head_height * head_height - flat_radius * flat_radius) / (
            2.0 * head_height
        )
        sphere = math.sqrt(flat_radius * flat_radius + center * center)

        def dome_height(rho: float) -> float:
            return center - math.sqrt(max(sphere * sphere - rho * rho, 0.0))

        samples = 8
        rho_values = [
            flat_radius + (radius - flat_radius) * index / samples
            for index in range(samples + 1)
        ]
        columns = [
            [(rho * cosine, rho * sine, dome_height(rho)) for rho in rho_values]
            for cosine, sine in stations
        ]
        append_wall_grid(facets, columns)
        face_ring = [column[0] for column in columns]
        _append_flat_face(facets, stations, face_ring, drive, drive_size, drive_depth)
        top_ring = [column[-1] for column in columns]
    else:
        raise ValueError(f"head: unsupported head kind {kind!r}")

    shank_ring = _ring(stations, [shank_radius] * count, head_height)
    append_ring_band(facets, shank_ring, top_ring, facing_up=True)
    return facets, head_height, shank_ring
