from __future__ import annotations

import asyncio
import hashlib
import io
import json
import struct
import zipfile
from collections import Counter
from typing import Any

import pytest

from app.main import app
from app.schemas import ScrewRequest
from app.screws import build_screw_zip, generate_screw_nut, generate_screw_rod, generate_washer

from conftest import parse_binary_stl


SCREW_CASES: dict[str, dict[str, Any]] = {
    "rod_m12": dict(display="rod", d=12, pitch=1.5, length=30),
    "rod_m12_trap": dict(display="rod", d=12, pitch=1.5, profile="trapezoidal", length=30),
    "rod_m14_acme": dict(display="rod", d=14, pitch=2, profile="acme", length=30),
    "rod_m12_butt": dict(display="rod", d=12, pitch=1.5, profile="buttress", length=30),
    "rod_m12_sq": dict(display="rod", d=12, pitch=1.5, profile="square", length=30),
    "rod_m12_2start": dict(display="rod", d=12, pitch=1.5, starts=2, length=30),
    "rod_m12_lh": dict(display="rod", d=12, pitch=1.5, left_handed=True, length=30),
    "rod_m12_bevel": dict(
        display="rod", d=12, pitch=1.5, blunt_start="none", rod_bevel="both", length=30
    ),
    "rod_m12_el": dict(display="rod", d=12, pitch=1.5, end_length=5, length=30),
    "rod_m12_r1": dict(display="rod", d=12, pitch=1.5, resolution=1, length=30),
    "nut_m12": dict(display="nut", d=12, pitch=1.5, nut_width=18, nut_thickness=8),
    "nut_m12_round": dict(
        display="nut", d=12, pitch=1.5, nut_shape="round", nut_width=18, nut_thickness=8
    ),
    "nut_m12_square": dict(
        display="nut", d=12, pitch=1.5, nut_shape="square", nut_width=18, nut_thickness=8
    ),
    "nut_m6": dict(display="nut", d=6, pitch=1, nut_width=10, nut_thickness=5.2),
    "washer_m6": dict(
        display="washer", washer_id=6.4, washer_od=12, washer_height=1.6, d=6, pitch=1
    ),
    "washer_m6_large": dict(
        display="washer", washer_id=6.4, washer_od=24, washer_height=2.0, d=6, pitch=1
    ),
    "washer_m5_ch": dict(
        display="washer",
        washer_id=5.3,
        washer_od=10,
        washer_height=1.0,
        washer_chamfer=0.5,
        d=5,
        pitch=0.8,
    ),
    "screw_m6_socket": dict(
        display="rod", d=6, pitch=1, length=16, head="socket", head_diameter=10,
        head_height=6, drive="hex", drive_size=5, drive_depth=3,
    ),
    "screw_m6_hexhead": dict(
        display="rod", d=6, pitch=1, length=16, head="hex", head_diameter=10, head_height=4
    ),
    "screw_m5_button": dict(
        display="rod", d=5, pitch=0.8, length=16, head="button", head_diameter=9.5,
        head_height=2.75, drive="hex", drive_size=3, drive_depth=1.3,
    ),
    "screw_m6_flat": dict(
        display="rod", d=6, pitch=1, length=16, head="flat", head_diameter=11.76,
        drive="hex", drive_size=4, drive_depth=2.5,
    ),
    "screw_m6_pan": dict(
        display="rod", d=6, pitch=1, length=16, head="pan", head_diameter=12, head_height=4.6
    ),
    "screw_m6_cheese": dict(
        display="rod", d=6, pitch=1, length=16, head="cheese", head_diameter=10,
        head_height=3.9,
    ),
    "screw_m6_torx": dict(
        display="rod", d=6, pitch=1, length=16, head="socket", head_diameter=10,
        head_height=6, drive="torx", drive_size=5.6, drive_depth=3,
    ),
    "set_m12": dict(
        display="all", d=12, pitch=1.75, length=30, nut_width=18, nut_thickness=10.8,
        washer_id=13, washer_od=24, washer_height=2.5,
    ),
}

SCAD_REFERENCE_BBOXES: dict[str, tuple[tuple[float, ...], int]] = {
    "rod_m12": ((-6.0, -6.0, 0.0, 6.0, 6.0, 30.0), 28428),
    "rod_m12_trap": ((-6.0, -6.0, 0.0, 6.0, 6.0, 30.0), 28588),
    "rod_m14_acme": ((-7.0, -7.0, 0.0, 7.0, 7.0, 30.0), 21404),
    "rod_m12_butt": ((-6.0, -6.0, 0.0, 6.0, 6.0, 30.0), 35302),
    "rod_m12_sq": ((-6.0, -6.0, 0.0, 6.0, 6.0, 30.0), 28780),
    "rod_m12_2start": ((-6.0, -6.0, 0.0, 6.0, 6.0, 30.0), 28428),
    "rod_m12_lh": ((-6.0, -6.0, 0.0, 6.0, 6.0, 30.0), 28428),
    "rod_m12_bevel": ((-6.0, -6.0, 0.0, 6.0, 6.0, 30.0), 32168),
    "rod_m12_r1": ((-6.0, -5.9963, 0.0, 6.0, 5.9963, 30.0), 14212),
    "nut_m12": ((-9.0, -10.2884, 0.0, 9.0, 10.2884, 8.0), 9496),
    "nut_m12_round": ((-9.0, -9.0, 0.0, 9.0, 9.0, 8.0), 8088),
    "nut_m12_square": ((-9.0, -9.0, 0.0, 9.0, 9.0, 8.0), 6680),
}

REFERENCE_BBOXES: dict[str, tuple[float, ...]] = {
    "washer_m6": (12.0, 12.0, 1.6),
    "washer_m6_large": (24.0, 24.0, 2.0),
    "washer_m5_ch": (10.0, 10.0, 1.0),
    "screw_m6_socket": (10.0, 10.0, 22.0),
    "screw_m6_hexhead": (10.0, 11.432, 20.0),
    "screw_m5_button": (9.5, 9.5, 18.75),
    "screw_m6_flat": (11.76, 11.76, 16.01),
    "screw_m6_pan": (12.0, 12.0, 20.598),
    "screw_m6_cheese": (10.0, 10.0, 19.899),
    "screw_m6_torx": (10.0, 10.0, 22.0),
    "nut_m6": (10.0, 11.432, 5.2),
}

GOLDEN_SHA256: dict[str, str] = {
    "rod_m12": "d7a6e65141171bab56c7b39a1b7933097d0793ff8cd26775d956d3f81fab9309",
    "rod_m12_trap": "5c4a391831a77701371d3d49054a5ed3f7d6b1924896e1a0b3e496ba41799236",
    "rod_m14_acme": "d3a217555606eadc9ffd9e5d335c694ffad78bf15d68549f33a3c85c0b848e44",
    "rod_m12_butt": "9ea2a34c6ae320ee4213a540e22f458c85afa402a61a9621033771edb8833673",
    "rod_m12_sq": "c2f37353c82d2191b2b9601463672071d07fb01f38b02475b0c79f805a95ce22",
    "rod_m12_2start": "3987a1ee1485db92a95ed8f404c397e90e573ce9a259260a9f574077d9dee92f",
    "rod_m12_lh": "870a9afea92522b6b72f4fe0484b2ee7a4ef3625acb5d4a023dc0d472103ac17",
    "rod_m12_bevel": "ed5b504cd81cb13791d36de325c4f6f7d15d6ddec4d77f8ae0dabe12c20cd9b1",
    "rod_m12_el": "e7ea98c904b554c3cdde88145768cf80ffe9cf088a55feb529676add0e039ccf",
    "rod_m12_r1": "1c0710948f657aa25bbbe5526f93c49b3da86e07904bd89230d99b8089f22baf",
    "nut_m12": "8141ab3dfb5ca1870be9d3f89d307394ec50256aae0f5753e084ee5b370b2e2b",
    "nut_m12_round": "91f1c4bf8a726ab711340da285a638be261ec1c78d9968bf2fc9299605c20291",
    "nut_m12_square": "0eded43788df97fa240d9cdd9f348360b68cc4772d6eccadae590da459ce2f5b",
    "nut_m6": "d26e4ddba0cba9bdae56fb010bc716c9bd068e17d1bc27ff2256a232732296c6",
    "washer_m6": "6e14ece5762fb8e2b4e4b5aeacfcf34b9a62f94cb8fdaa849b2cc3f4af088272",
    "washer_m6_large": "759bd4eba98a83184dc2000433e42c4b3b8891eeda57c8290cc50a26f7d7ad1a",
    "washer_m5_ch": "f81c4ff2c6ecdb759bad2878275b678d290bd4e57b602be3db9547c6e7303b4f",
    "screw_m6_socket": "b842aba05f07dc1c6e38975b50b1b326e2c6fb80fdbad14edb780f4951b09c84",
    "screw_m6_hexhead": "b6bd1d26e0b6c6a6de5709c6b359d23e7a3e940315bc2de8c08d258c677e46cb",
    "screw_m5_button": "79f9268d46939520e867f0e8ea7d1e403fc57873863d613039c881efb099ed47",
    "screw_m6_flat": "3d62578503e2f424a079c012af1cacc2bcd60bd85bba833a6d0fc8926ae9d62e",
    "screw_m6_pan": "88e43863aaae9855ffc97797157431fa758ed75ea0d33c2d8efd57c49e3cedcc",
    "screw_m6_cheese": "7d95b829397e80cdd3934a9e02ce0a3bd01d07bc34b51415df9a92a510d5628d",
    "screw_m6_torx": "95045fe8546536f404c83aed127dc9a215d69196e9ea1b1588006c8daa9a22db",
    "set_m12": "3bc0789e50cde97fd8b1defdf9e607f67c3f29fbb853edae56ff5475ddbe2c16",
}


def _generate(name: str) -> bytes:
    request = ScrewRequest(gear_type="Screw", **SCREW_CASES[name])
    if request.display == "rod":
        return generate_screw_rod(request)
    if request.display == "nut":
        return generate_screw_nut(request)
    if request.display == "washer":
        return generate_washer(request)
    return build_screw_zip(request)


def _bbox(blob: bytes) -> tuple[float, ...]:
    mins = [float("inf")] * 3
    maxs = [float("-inf")] * 3
    for facet in parse_binary_stl(blob).facets:
        for vertex in facet.vertices:
            for axis in range(3):
                mins[axis] = min(mins[axis], vertex[axis])
                maxs[axis] = max(maxs[axis], vertex[axis])
    return (*mins, *maxs)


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
    blob: bytes, z_low: float, z_high: float, radius_cap: float
) -> tuple[float, float]:
    lowest = float("inf")
    highest = 0.0
    for facet in parse_binary_stl(blob).facets:
        for x_value, y_value, z_value in facet.vertices:
            if z_low <= z_value <= z_high:
                radius = (x_value * x_value + y_value * y_value) ** 0.5
                if radius < radius_cap:
                    lowest = min(lowest, radius)
                    highest = max(highest, radius)
    return lowest, highest


@pytest.mark.parametrize("name", sorted(SCAD_REFERENCE_BBOXES))
def test_screw_matches_reference_bbox(name: str) -> None:
    expected, reference_facets = SCAD_REFERENCE_BBOXES[name]
    blob = _generate(name)
    actual = _bbox(blob)
    for actual_value, expected_value in zip(actual, expected, strict=True):
        assert abs(actual_value - expected_value) <= 0.1
    facets = parse_binary_stl(blob).facets
    assert 0.4 * reference_facets <= len(facets) <= 2.0 * reference_facets


@pytest.mark.parametrize("name", sorted(REFERENCE_BBOXES))
def test_screw_matches_reference_dimensions(name: str) -> None:
    expected = REFERENCE_BBOXES[name]
    blob = _generate(name)
    bbox = _bbox(blob)
    spans = (bbox[3] - bbox[0], bbox[4] - bbox[1], bbox[5] - bbox[2])
    for actual_value, expected_value in zip(spans, expected, strict=True):
        assert abs(actual_value - expected_value) <= 0.1


@pytest.mark.parametrize("name", sorted(set(SCREW_CASES) - {"set_m12"}))
def test_screw_meshes_are_watertight(name: str) -> None:
    blob = _generate(name)
    assert _directed_open_edges(blob) == 0
    assert _signed_volume(blob) > 0.0


def test_thread_depth_matches_iso_anchor() -> None:
    blob = _generate("rod_m12")
    root, major = _radial_range(blob, 14.0, 16.0, 99.0)
    assert abs(major - 6.0) <= 1e-3
    assert abs(root - 5.1881) <= 1e-3


def test_nut_bore_matches_measured_anchor() -> None:
    blob = _generate("nut_m12")
    ridge, groove = _radial_range(blob, 3.5, 4.5, 7.0)
    assert abs(2.0 * groove - 12.4818) <= 0.01
    assert abs(2.0 * ridge - 10.858) <= 0.01


def test_nut_hex_flats_match_reference() -> None:
    blob = _generate("nut_m12")
    bbox = _bbox(blob)
    assert abs((bbox[3] - bbox[0]) - 18.0) <= 1e-3
    assert abs((bbox[4] - bbox[1]) - 20.5768) <= 1e-2


@pytest.mark.parametrize("name", sorted(GOLDEN_SHA256))
def test_screw_output_matches_frozen_golden(name: str) -> None:
    assert hashlib.sha256(_generate(name)).hexdigest() == GOLDEN_SHA256[name]


async def _asgi_request(
    method: str,
    path: str,
    body: dict[str, Any] | bytes | None = None,
    content_type: str = "application/json",
) -> tuple[int, dict[str, str], bytes]:
    if isinstance(body, bytes):
        raw_body = body
    else:
        raw_body = json.dumps(body).encode() if body is not None else b""
    request_sent = False
    messages: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        nonlocal request_sent
        if request_sent:
            return {"type": "http.disconnect"}
        request_sent = True
        return {"type": "http.request", "body": raw_body, "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        messages.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [(b"content-type", content_type.encode())],
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
        "root_path": "",
    }
    await app(scope, receive, send)
    start = next(
        message for message in messages if message["type"] == "http.response.start"
    )
    response_body = b"".join(
        message.get("body", b"")
        for message in messages
        if message["type"] == "http.response.body"
    )
    headers = {
        key.decode().lower(): value.decode() for key, value in start.get("headers", [])
    }
    return start["status"], headers, response_body


def test_generate_endpoint_returns_screw_rod_stl() -> None:
    status, headers, body = asyncio.run(
        _asgi_request(
            "POST",
            "/api/generate",
            {"gear_type": "Screw", "display": "rod", "d": 12, "pitch": 1.5, "length": 30},
        )
    )

    assert status == 200
    assert headers["content-disposition"] == (
        'attachment; filename="screw-d12-p1.5-triangular-l30-generatestl.com.stl"'
    )
    assert body[:80].rstrip() == b"GSTL SRWD12.000P1.500TRIL30.000S1R"


def test_generate_endpoint_returns_screw_set_zip() -> None:
    status, headers, body = asyncio.run(
        _asgi_request(
            "POST",
            "/api/generate",
            {
                "gear_type": "Screw", "display": "all", "d": 12, "pitch": 1.75,
                "length": 30, "nut_width": 18, "nut_thickness": 10.8,
                "washer_id": 13, "washer_od": 24, "washer_height": 2.5,
            },
        )
    )

    assert status == 200
    assert headers["content-disposition"] == (
        'attachment; filename="screw-set-d12-p1.75-generatestl.com.zip"'
    )
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        assert archive.namelist() == [
            "screw-d12-p1.75-triangular-l30-generatestl.com.stl",
            "nut-d12-p1.75-hex-generatestl.com.stl",
            "washer-id13-od24-generatestl.com.stl",
            "README.txt",
        ]
        readme = archive.read("README.txt").decode()
        assert "generatestl.com" in readme


@pytest.mark.parametrize(
    ("overrides", "field"),
    (
        ({"pitch": 8.0}, "pitch"),
        ({"length": 2.5}, "length"),
        ({"end_length": 20.0}, "end_length"),
        ({"head": "socket"}, "head_diameter"),
        (
            {
                "d": 6, "pitch": 1, "length": 16, "head": "socket",
                "head_diameter": 10, "head_height": 6, "drive": "hex",
            },
            "drive_size",
        ),
        (
            {
                "d": 6, "pitch": 1, "length": 16, "head": "socket",
                "head_diameter": 10, "head_height": 6,
                "drive": "hex", "drive_size": 9.5, "drive_depth": 3,
            },
            "drive_size",
        ),
        ({"display": "nut"}, "nut_width"),
        ({"display": "nut", "nut_width": 12.5, "nut_thickness": 8}, "nut_width"),
        ({"display": "washer"}, "washer_id"),
        ({"display": "washer", "washer_id": 13, "washer_od": 13.2, "washer_height": 2.5}, "washer_od"),
    ),
)
def test_generate_endpoint_rejects_invalid_screw_parameters(
    overrides: dict[str, Any], field: str
) -> None:
    body = {"gear_type": "Screw", "display": "rod", "d": 12, "pitch": 1.5, "length": 30}
    body.update(overrides)

    status, _, response_body = asyncio.run(_asgi_request("POST", "/api/generate", body))

    assert status == 422
    assert field in response_body.decode()


@pytest.mark.parametrize(
    ("name", "expected"),
    (
        (
            "screw_m6_socket",
            {
                "gear_code": "SRW", "diameter": 6.0, "pitch": 1.0, "profile": "triangular",
                "length": 16.0, "starts": 1, "left_handed": False, "head": "socket",
                "head_diameter": 10.0, "head_height": 6.0, "drive": "hex", "drive_size": 5.0,
            },
        ),
        (
            "rod_m12_lh",
            {
                "gear_code": "SRW", "diameter": 12.0, "pitch": 1.5, "profile": "triangular",
                "length": 30.0, "starts": 1, "left_handed": True, "head": "none",
            },
        ),
        (
            "nut_m12_round",
            {
                "gear_code": "SNU", "diameter": 12.0, "pitch": 1.5, "profile": "triangular",
                "nut_width": 18.0, "nut_thickness": 8.0, "nut_shape": "round",
            },
        ),
        (
            "washer_m5_ch",
            {
                "gear_code": "SWA", "washer_id": 5.3, "washer_od": 10.0,
                "washer_height": 1.0,
            },
        ),
    ),
)
def test_inspect_roundtrip_recovers_screw_parameters(
    name: str, expected: dict[str, Any]
) -> None:
    blob = _generate(name)

    status, _, body = asyncio.run(
        _asgi_request("POST", "/api/inspect", blob, content_type="application/octet-stream")
    )

    assert status == 200
    payload = json.loads(body)
    for key, value in expected.items():
        assert payload[key] == value, (key, payload.get(key))
    assert payload["facets"] == len(parse_binary_stl(blob).facets)
