from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import struct
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any, Callable

import pytest

from app.bearings import generate_bearing
from app.boxes import build_box_zip, generate_box, generate_box_lid
from app.grilles import generate_grille
from app.pegboard import build_pegboard_zip, generate_pegboard_board, generate_pegboard_screw
from app.schemas import BearingRequest, BoxRequest, GrilleRequest, PegboardRequest

from conftest import parse_binary_stl
from test_screws import _asgi_request


# Reference meshes exported from Ada Cohen's MIT-licensed bearing-generator.
# Vendored under tests/goldens/osuushi-bearing/; override with OSUUSHI_REF_DIR.
OSUUSHI_EXPORTS = Path(
    os.environ.get(
        "OSUUSHI_REF_DIR",
        str(Path(__file__).parent / "goldens" / "osuushi-bearing"),
    )
)

BEARING_CASES = {
    "bearing_2_default": (
        dict(rings=2, outer_diameter=22, bore_diameter=8, width=7, clearance=0.3),
        9600, "bearing-2-ring-8-22-7-0.3.stl",
    ),
    "bearing_2_50": (
        dict(rings=2, outer_diameter=50, bore_diameter=20, width=10, clearance=0),
        9600, "bearing-2-ring-20-50-10-0.stl",
    ),
    "bearing_2_62": (
        dict(rings=2, outer_diameter=62, bore_diameter=32, width=15, clearance=0.5),
        9600, "bearing-2-ring-32-62-15-0.5.stl",
    ),
    "bearing_3_default": (
        dict(rings=3, outer_diameter=22, bore_diameter=8, width=7, clearance=0.3),
        16800, "bearing-3-ring-8-22-7-0.3.stl",
    ),
    "bearing_3_40": (
        dict(rings=3, outer_diameter=40, bore_diameter=16, width=12, clearance=0.2),
        16800, "bearing-3-ring-16-40-12-0.2.stl",
    ),
    "bearing_3_62": (
        dict(rings=3, outer_diameter=62, bore_diameter=32, width=15, clearance=0.5),
        16800, "bearing-3-ring-32-62-15-0.5.stl",
    ),
}

PART_CASES: dict[str, Callable[[], bytes]] = {
    "bearing_2_default": lambda: generate_bearing(
        BearingRequest(gear_type="Bearing", **BEARING_CASES["bearing_2_default"][0])
    ),
    "bearing_2_50": lambda: generate_bearing(
        BearingRequest(gear_type="Bearing", **BEARING_CASES["bearing_2_50"][0])
    ),
    "bearing_3_default": lambda: generate_bearing(
        BearingRequest(gear_type="Bearing", **BEARING_CASES["bearing_3_default"][0])
    ),
    "bearing_3_40": lambda: generate_bearing(
        BearingRequest(gear_type="Bearing", **BEARING_CASES["bearing_3_40"][0])
    ),
    "board_6x6": lambda: generate_pegboard_board(
        PegboardRequest(gear_type="Pegboard", display="board", columns=6, rows=6)
    ),
    "board_2x2_plain": lambda: generate_pegboard_board(
        PegboardRequest(
            gear_type="Pegboard", display="board", columns=2, rows=2,
            thickness=2, threaded=False,
        )
    ),
    "pb_screw_std": lambda: generate_pegboard_screw(
        PegboardRequest(gear_type="Pegboard", display="screw")
    ),
    "pb_screw_low": lambda: generate_pegboard_screw(
        PegboardRequest(gear_type="Pegboard", display="screw", screw_style="lowprofile")
    ),
    "box_default": lambda: generate_box(BoxRequest(gear_type="Box", display="box")),
    "lid_default": lambda: generate_box_lid(BoxRequest(gear_type="Box", display="lid")),
    "grille_slats": lambda: generate_grille(
        GrilleRequest(gear_type="Grille", pattern="slats")
    ),
    "grille_hex": lambda: generate_grille(GrilleRequest(gear_type="Grille", pattern="hex")),
    "grille_circles": lambda: generate_grille(
        GrilleRequest(gear_type="Grille", pattern="circles")
    ),
    "grille_solid": lambda: generate_grille(
        GrilleRequest(gear_type="Grille", pattern="solid")
    ),
    "grille_mount": lambda: generate_grille(
        GrilleRequest(gear_type="Grille", pattern="hex", mount_holes=4, frame_width=10)
    ),
    "grille_round_hex": lambda: generate_grille(
        GrilleRequest(gear_type="Grille", shape="round", pattern="hex")
    ),
    "grille_horiz": lambda: generate_grille(
        GrilleRequest(gear_type="Grille", pattern="slats", slat_direction="horizontal")
    ),
}

GOLDEN_SHA256 = {
    "bearing_2_default": "bbe3efd377fadbaa0b01a830f9b1465da80727d57d935d953714817d38d2c86b",
    "bearing_2_50": "7bc72365688325e9a5410c9b1f69971e671af3e2beffc92fbf6f8f07770faa52",
    "bearing_3_default": "3456ade59e26e267ed590a06af0c0c58e933d0112d685c5fde3a1024c507ecea",
    "bearing_3_40": "095bd3a2470aa792dc299ea31e7e18c6cc959a6529db7d1458c2467c9d432653",
    "board_6x6": "7c958874b46b469521a9b1415560d9fd6364b4500376285e77b236afb7f66f1e",
    "board_2x2_plain": "d3752d0936b8930b8d31d1889638b35bd27c042d18ea3de674bef7ef5c5ddd31",
    "pb_screw_std": "9e134475e0bd46a159d9c3fb40d86007f21c45316d652750e284a7c7b5e91802",
    "pb_screw_low": "7f48da28d4688597911df0bd9068adab915c52e18a755ee71c31191674429701",
    "box_default": "7522207020271a9605aff42b91809a4c41d54b3e8262820525645a3d459c35a9",
    "lid_default": "982cb916d51d7910fdd90d83eb8fae7268af07bb4653a8616f9bd81803d00466",
    "grille_slats": "d7b9e1dff7ebff2983566e69555f0e07c5a34d983204c912e2329a6f3ab99196",
    "grille_hex": "ec0964d738f661df2f67cf8d3e168a5c8aa2f658156fddd4b9ac939cd5bd2f5b",
    "grille_circles": "28490b1c587f22a1ac6c89157cfc93fb2e52c0bbdcd5ef2427fb2dc4aaee33ac",
    "grille_solid": "8701e296ba8c5e4d3b9941b7d037b086f7ed6159dcb9151df114b81a0c185f72",
    "grille_mount": "d83bb474e60230f37239f2a58b9ee3cd1354fb09bedf60dee66398e08471b762",
    "grille_round_hex": "3139afb5b91431e700335cc8839453308db922f0abeca4c36f3f7a586eeb056d",
    "grille_horiz": "4b912ec9021b4e59298c90080f44e48347543fbfa0302c1a24bef00ed551f28c",
}


def _bbox(blob: bytes) -> tuple[float, ...]:
    mins = [float("inf")] * 3
    maxs = [float("-inf")] * 3
    for facet in parse_binary_stl(blob).facets:
        for vertex in facet.vertices:
            for axis in range(3):
                mins[axis] = min(mins[axis], vertex[axis])
                maxs[axis] = max(maxs[axis], vertex[axis])
    return (*mins, *maxs)


def _spans(blob: bytes) -> tuple[float, float, float]:
    box = _bbox(blob)
    return (box[3] - box[0], box[4] - box[1], box[5] - box[2])


def _directed_open_edges(blob: bytes) -> int:
    edges: Counter[tuple] = Counter()
    for facet in parse_binary_stl(blob).facets:
        vertices = tuple(
            tuple(round(value, 5) for value in vertex) for vertex in facet.vertices
        )
        for index in range(3):
            edges[(vertices[index], vertices[(index + 1) % 3])] += 1
    return sum(
        1 for edge, count in edges.items() if edges.get((edge[1], edge[0]), 0) != count
    )


def _signed_volume(blob: bytes) -> float:
    total = 0.0
    for facet in parse_binary_stl(blob).facets:
        first, second, third = facet.vertices
        total += (
            first[0] * (second[1] * third[2] - second[2] * third[1])
            - first[1] * (second[0] * third[2] - second[2] * third[0])
            + first[2] * (second[0] * third[1] - second[1] * third[0])
        ) / 6.0
    return total


def _radial_range(
    blob: bytes,
    center: tuple[float, float],
    z_low: float,
    z_high: float,
    radius_cap: float,
) -> tuple[float, float]:
    lowest = float("inf")
    highest = 0.0
    for facet in parse_binary_stl(blob).facets:
        for x_value, y_value, z_value in facet.vertices:
            if z_low <= z_value <= z_high:
                radius = (
                    (x_value - center[0]) ** 2 + (y_value - center[1]) ** 2
                ) ** 0.5
                if radius < radius_cap:
                    lowest = min(lowest, radius)
                    highest = max(highest, radius)
    return lowest, highest


@pytest.mark.parametrize("name", sorted(BEARING_CASES))
def test_bearing_matches_reference_triangles_and_bbox(name: str) -> None:
    params, expected_triangles, _ = BEARING_CASES[name]
    blob = generate_bearing(BearingRequest(gear_type="Bearing", **params))
    mesh = parse_binary_stl(blob)
    assert len(mesh.facets) == expected_triangles
    spans = _spans(blob)
    assert abs(spans[0] - params["outer_diameter"]) <= 1e-3
    assert abs(spans[1] - params["outer_diameter"]) <= 1e-3
    assert abs(spans[2] - params["width"]) <= 1e-3


@pytest.mark.skipif(
    not OSUUSHI_EXPORTS.exists(), reason="osuushi reference exports not available"
)
@pytest.mark.parametrize("name", sorted(BEARING_CASES))
def test_bearing_vertices_match_osuushi_reference(name: str) -> None:
    params, _, reference_name = BEARING_CASES[name]
    blob = generate_bearing(BearingRequest(gear_type="Bearing", **params))
    reference = (OSUUSHI_EXPORTS / reference_name).read_bytes()

    def vertex_set(data: bytes) -> set:
        return {
            tuple(round(value, 4) for value in vertex)
            for facet in parse_binary_stl(data).facets
            for vertex in facet.vertices
        }

    assert vertex_set(blob) == vertex_set(reference)


def test_pegboard_board_matches_measured_anchors() -> None:
    blob = PART_CASES["board_6x6"]()
    spans = _spans(blob)
    assert abs(spans[0] - 143.5) <= 1e-3
    assert abs(spans[1] - 143.5) <= 1e-3
    assert abs(spans[2] - 8.0) <= 1e-3
    crest, groove = _radial_range(blob, (12.0, 12.0), 2.0, 6.0, 10.0)
    assert abs(crest - 6.813) <= 0.1
    assert abs(groove - 8.665) <= 0.1

    plain = PART_CASES["board_2x2_plain"]()
    plain_spans = _spans(plain)
    assert abs(plain_spans[0] - 47.5) <= 1e-3
    assert abs(plain_spans[2] - 2.0) <= 1e-3
    bore, _ = _radial_range(plain, (12.0, 12.0), -0.1, 2.1, 8.5)
    assert abs(bore - 8.3) <= 0.05


def test_pegboard_screw_matches_measured_anchors() -> None:
    blob = PART_CASES["pb_screw_std"]()
    spans = _spans(blob)
    assert abs(spans[0] - 23.5) <= 0.1
    assert abs(spans[2] - 20.0) <= 0.1
    root, major = _radial_range(blob, (0.0, 0.0), 14.0, 18.0, 99.0)
    assert abs(root - 6.758) <= 0.1
    assert abs(major - 7.911) <= 0.1

    low = PART_CASES["pb_screw_low"]()
    low_spans = _spans(low)
    assert abs(low_spans[0] - 24.0) <= 0.1
    assert abs(low_spans[2] - 16.0) <= 0.1


def test_box_dimensions_follow_walls() -> None:
    request = BoxRequest(gear_type="Box", display="box")
    blob = generate_box(request)
    spans = _spans(blob)
    assert spans == pytest.approx((100.0, 60.0, 40.0), abs=1e-4)
    rim_x = set()
    rim_y = set()
    for facet in parse_binary_stl(blob).facets:
        for x_value, y_value, z_value in facet.vertices:
            if abs(z_value - 40.0) < 1e-6:
                rim_x.add(round(abs(x_value), 4))
                rim_y.add(round(abs(y_value), 4))
    assert rim_x == {48.4, 50.0}
    assert rim_y == {28.4, 30.0}

    lid = generate_box_lid(request)
    lid_spans = _spans(lid)
    assert lid_spans == pytest.approx((100.0, 60.0, 1.6 + 6.0), abs=1e-4)


def test_grille_dimensions_and_patterns() -> None:
    for name in ("grille_slats", "grille_hex", "grille_circles", "grille_solid"):
        spans = _spans(PART_CASES[name]())
        assert abs(spans[0] - 120.0) <= 1e-3
        assert abs(spans[2] - 3.0) <= 1e-3
    solid_volume = _signed_volume(PART_CASES["grille_solid"]())
    hex_volume = _signed_volume(PART_CASES["grille_hex"]())
    assert solid_volume == pytest.approx(120.0 * 120.0 * 3.0, rel=1e-4)
    assert hex_volume < solid_volume * 0.8
    round_spans = _spans(PART_CASES["grille_round_hex"]())
    assert abs(round_spans[0] - 120.0) <= 0.1


@pytest.mark.parametrize("name", sorted(PART_CASES))
def test_part_meshes_are_watertight(name: str) -> None:
    blob = PART_CASES[name]()
    assert _directed_open_edges(blob) == 0
    assert _signed_volume(blob) > 0.0


@pytest.mark.parametrize("name", sorted(GOLDEN_SHA256))
def test_part_output_matches_frozen_golden(name: str) -> None:
    assert hashlib.sha256(PART_CASES[name]()).hexdigest() == GOLDEN_SHA256[name]


def test_part_zip_bundles_contain_readme() -> None:
    pegboard_zip = build_pegboard_zip(
        PegboardRequest(gear_type="Pegboard", display="all", columns=2, rows=3, resolution=2)
    )
    with zipfile.ZipFile(io.BytesIO(pegboard_zip)) as archive:
        assert archive.namelist() == [
            "pegboard-board-2x3-t8-thread-generatestl.com.stl",
            "pegboard-screw-standard-generatestl.com.stl",
            "README.txt",
        ]
        assert "generatestl.com" in archive.read("README.txt").decode()
    box_zip = build_box_zip(BoxRequest(gear_type="Box", display="all"))
    with zipfile.ZipFile(io.BytesIO(box_zip)) as archive:
        assert archive.namelist() == [
            "box-100x60x40-w1.6-generatestl.com.stl",
            "box-lid-100x60-w1.6-generatestl.com.stl",
            "README.txt",
        ]


@pytest.mark.parametrize(
    ("payload", "filename", "tag_prefix"),
    (
        (
            {"gear_type": "Bearing", "rings": 2, "outer_diameter": 22, "bore_diameter": 8, "width": 7},
            'attachment; filename="bearing-2ring-od22-bd8-w7-generatestl.com.stl"',
            b"GSTL BRG2OD22.000BD8.000W7.000C0.300",
        ),
        (
            {"gear_type": "Pegboard", "display": "board", "columns": 2, "rows": 2, "resolution": 2},
            'attachment; filename="pegboard-board-2x2-t8-thread-generatestl.com.stl"',
            b"GSTL PBB2X2T8.000TH",
        ),
        (
            {"gear_type": "Box", "display": "box"},
            'attachment; filename="box-100x60x40-w1.6-generatestl.com.stl"',
            b"GSTL BOXW100.000D60.000H40.000S1.600B1.600",
        ),
        (
            {"gear_type": "Grille", "pattern": "hex"},
            'attachment; filename="grille-120x120-hex-generatestl.com.stl"',
            b"GSTL GRLRCTW120.000D120.000T3.000HEX",
        ),
    ),
)
def test_generate_endpoint_returns_part_files(
    payload: dict[str, Any], filename: str, tag_prefix: bytes
) -> None:
    status, headers, body = asyncio.run(_asgi_request("POST", "/api/generate", payload))

    assert status == 200
    assert headers["content-disposition"] == filename
    assert body[:80].rstrip() == tag_prefix


@pytest.mark.parametrize(
    ("payload", "field"),
    (
        ({"gear_type": "Bearing", "rings": 2, "outer_diameter": 22, "bore_diameter": 18, "width": 7}, "bore_diameter"),
        ({"gear_type": "Pegboard", "display": "board", "thickness": 3}, "thickness"),
        ({"gear_type": "Box", "display": "box", "wall": 6, "box_width": 14, "box_depth": 14}, "wall"),
        ({"gear_type": "Grille", "pattern": "hex", "hole_size": 11}, "hole_size"),
        ({"gear_type": "Grille", "shape": "round", "mount_holes": 4}, "mount_holes"),
    ),
)
def test_generate_endpoint_rejects_invalid_part_parameters(
    payload: dict[str, Any], field: str
) -> None:
    status, _, body = asyncio.run(_asgi_request("POST", "/api/generate", payload))

    assert status == 422
    assert field in body.decode()


@pytest.mark.parametrize(
    ("name", "expected"),
    (
        (
            "bearing_2_default",
            {
                "gear_code": "BRG", "rings": 2, "bearing_od": 22.0, "bearing_bd": 8.0,
                "bearing_width": 7.0, "bearing_clearance": 0.3,
            },
        ),
        (
            "board_6x6",
            {"gear_code": "PBB", "columns": 6, "rows": 6, "thickness": 8.0, "threaded": True},
        ),
        ("pb_screw_low", {"gear_code": "PBS", "screw_style": "lowprofile"}),
        (
            "box_default",
            {
                "gear_code": "BOX", "box_width": 100.0, "box_depth": 60.0,
                "box_height": 40.0, "wall": 1.6, "bottom": 1.6,
            },
        ),
        (
            "lid_default",
            {
                "gear_code": "BLD", "box_width": 100.0, "box_depth": 60.0,
                "lid_thickness": 1.6, "lip_height": 6.0, "lid_clearance": 0.2,
            },
        ),
        (
            "grille_round_hex",
            {
                "gear_code": "GRL", "shape": "round", "grille_width": 120.0,
                "thickness": 3.0, "pattern": "hex",
            },
        ),
    ),
)
def test_inspect_roundtrip_recovers_part_parameters(
    name: str, expected: dict[str, Any]
) -> None:
    blob = PART_CASES[name]()

    status, _, body = asyncio.run(
        _asgi_request("POST", "/api/inspect", blob, content_type="application/octet-stream")
    )

    assert status == 200
    payload = json.loads(body)
    for key, value in expected.items():
        assert payload[key] == value, (key, payload.get(key))
