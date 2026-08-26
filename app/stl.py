from __future__ import annotations

import math
import struct
from collections.abc import Iterable, Mapping, Sequence


Point2D = tuple[float, float]
Point3D = tuple[float, float, float]
Triangle = tuple[int, int, int]
Edge = tuple[int, int]
Facet = tuple[Point3D, Point3D, Point3D, Point3D, int]


def normal(first: Point3D, second: Point3D, third: Point3D) -> Point3D:
    ux, uy, uz = (second[index] - first[index] for index in range(3))
    vx, vy, vz = (third[index] - first[index] for index in range(3))
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    length = math.sqrt(nx * nx + ny * ny + nz * nz)
    if length == 0:
        raise ValueError("Degenerate facet")
    return (nx / length, ny / length, nz / length)


def extrude_facets(
    vertices: Mapping[int, Point2D],
    triangles: Sequence[Triangle],
    boundary: Iterable[Edge],
    height: float,
) -> list[Facet]:
    facets: list[Facet] = []
    boundary_set = set(boundary)

    def vertex(index: int, z_value: float) -> Point3D:
        x_value, y_value = vertices[index]
        return (x_value, y_value, z_value)

    for first_index, second_index, third_index in triangles:
        bottom_first = vertex(first_index, 0.0)
        bottom_second = vertex(second_index, 0.0)
        bottom_third = vertex(third_index, 0.0)
        top_first = vertex(first_index, height)
        top_second = vertex(second_index, height)
        top_third = vertex(third_index, height)
        facets.append(
            (
                normal(bottom_first, bottom_second, bottom_third),
                bottom_first,
                bottom_second,
                bottom_third,
                0,
            )
        )
        facets.append(
            (
                normal(top_first, top_third, top_second),
                top_first,
                top_third,
                top_second,
                0,
            )
        )

        triangle_edges = (
            (first_index, second_index),
            (second_index, third_index),
            (third_index, first_index),
        )
        for edge in triangle_edges:
            if edge not in boundary_set and edge[::-1] not in boundary_set:
                continue
            oriented = edge if edge in boundary_set else edge[::-1]
            if oriented[0] == oriented[1]:
                continue
            lower_first = vertex(oriented[0], 0.0)
            lower_second = vertex(oriented[1], 0.0)
            upper_second = vertex(oriented[1], height)
            upper_first = vertex(oriented[0], height)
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


def write_binary_stl(tag: str, facets: Sequence[Facet]) -> bytes:
    header = tag.encode("ascii")[:80].ljust(80, b" ")
    output = bytearray(header)
    output += struct.pack("<I", len(facets))
    for facet_normal, first, second, third, attribute in facets:
        output += struct.pack("<3f", *facet_normal)
        output += struct.pack("<3f", *first)
        output += struct.pack("<3f", *second)
        output += struct.pack("<3f", *third)
        output += struct.pack("<H", attribute)
    return bytes(output)


def extrude_binary_stl(
    vertices: Mapping[int, Point2D],
    triangles: Sequence[Triangle],
    boundary: Iterable[Edge],
    height: float,
    tag: str,
) -> bytes:
    return write_binary_stl(tag, extrude_facets(vertices, triangles, boundary, height))
