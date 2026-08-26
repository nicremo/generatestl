from __future__ import annotations

import math
import struct
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import pytest


BACKEND_ROOT = Path(__file__).parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


@dataclass(frozen=True)
class Facet:
    normal: tuple[float, float, float]
    vertices: tuple[
        tuple[float, float, float],
        tuple[float, float, float],
        tuple[float, float, float],
    ]
    attribute: int


@dataclass(frozen=True)
class BinaryStl:
    header: bytes
    facets: tuple[Facet, ...]


def parse_binary_stl(blob: bytes) -> BinaryStl:
    if len(blob) < 84:
        raise AssertionError("STL is shorter than its binary header")

    facet_count = struct.unpack_from("<I", blob, 80)[0]
    expected_size = 84 + facet_count * 50
    if len(blob) != expected_size:
        raise AssertionError(
            f"STL size is {len(blob)}, expected {expected_size} for {facet_count} facets"
        )

    facets: list[Facet] = []
    for offset in range(84, len(blob), 50):
        values = struct.unpack_from("<12fH", blob, offset)
        facets.append(
            Facet(
                normal=values[0:3],
                vertices=(values[3:6], values[6:9], values[9:12]),
                attribute=values[12],
            )
        )
    return BinaryStl(header=blob[:80], facets=tuple(facets))


def _rounded_vertex(
    vertex: tuple[float, float, float], digits: int = 4
) -> tuple[float, float, float]:
    return tuple(round(value, digits) for value in vertex)


def _assert_vertex_geometry_matches(
    actual_vertices: set[tuple[float, float, float]],
    golden_vertices: set[tuple[float, float, float]],
    tolerance: float = 1e-4,
) -> None:
    def assert_subset(
        needles: set[tuple[float, float, float]],
        candidates: set[tuple[float, float, float]],
    ) -> None:
        buckets: dict[tuple[int, int, int], list[tuple[float, float, float]]] = (
            defaultdict(list)
        )
        for candidate in candidates:
            key = tuple(math.floor(value / tolerance) for value in candidate)
            buckets[key].append(candidate)

        for needle in needles:
            center = tuple(math.floor(value / tolerance) for value in needle)
            nearby = (
                candidate
                for x_offset in (-1, 0, 1)
                for y_offset in (-1, 0, 1)
                for z_offset in (-1, 0, 1)
                for candidate in buckets.get(
                    (
                        center[0] + x_offset,
                        center[1] + y_offset,
                        center[2] + z_offset,
                    ),
                    (),
                )
            )
            assert any(
                max(
                    abs(left - right)
                    for left, right in zip(needle, candidate, strict=True)
                )
                <= tolerance
                for candidate in nearby
            ), f"No golden vertex within {tolerance} of {needle}"

    assert_subset(actual_vertices, golden_vertices)
    assert_subset(golden_vertices, actual_vertices)


def _winding_normal(facet: Facet) -> tuple[float, float, float]:
    a, b, c = facet.vertices
    ux, uy, uz = (b[index] - a[index] for index in range(3))
    vx, vy, vz = (c[index] - a[index] for index in range(3))
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    length = math.sqrt(nx * nx + ny * ny + nz * nz)
    if length == 0:
        return (0.0, 0.0, 0.0)
    return (nx / length, ny / length, nz / length)


def _open_edge_count(mesh: BinaryStl) -> int:
    edges: Counter[
        tuple[tuple[float, float, float], tuple[float, float, float]]
    ] = Counter()
    for facet in mesh.facets:
        vertices = tuple(_rounded_vertex(vertex) for vertex in facet.vertices)
        for index in range(3):
            first = vertices[index]
            second = vertices[(index + 1) % 3]
            edge = tuple(sorted((first, second)))
            edges[edge] += 1
    return sum(count == 1 for count in edges.values())


def assert_matches_golden(
    mesh_bytes: bytes,
    golden_path: Path,
    *,
    expected_cap_facets: int,
    expected_open_edges: int,
    facet_tolerance: int = 0,
) -> None:
    actual = parse_binary_stl(mesh_bytes)
    golden = parse_binary_stl(golden_path.read_bytes())

    assert actual.header == golden.header

    actual_caps = sum(abs(abs(facet.normal[2]) - 1.0) < 1e-6 for facet in actual.facets)
    golden_caps = sum(abs(abs(facet.normal[2]) - 1.0) < 1e-6 for facet in golden.facets)
    assert actual_caps == expected_cap_facets * 2
    assert actual_caps == golden_caps

    actual_vertices = {vertex for facet in actual.facets for vertex in facet.vertices}
    golden_vertices = {vertex for facet in golden.facets for vertex in facet.vertices}
    _assert_vertex_geometry_matches(actual_vertices, golden_vertices)

    for facet in actual.facets:
        winding = _winding_normal(facet)
        assert winding != (0.0, 0.0, 0.0)
        dot = sum(
            stored * calculated
            for stored, calculated in zip(facet.normal, winding, strict=True)
        )
        assert dot > 0.999
        assert facet.attribute == 0

    assert _open_edge_count(actual) <= expected_open_edges
    assert abs(len(actual.facets) - len(golden.facets)) <= facet_tolerance


@pytest.fixture
def golden_dir() -> Path:
    return Path(__file__).parent / "goldens"
