from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from app.gears.spur import generate_spur
from app.main import app
from app.schemas import SpurRequest

from conftest import assert_matches_golden


SPUR_CASES = (
    ("spur_none.stl", {"hole_type": "None"}, 760, 0, 0),
    ("spur_test.stl", {"hole_type": "Hollow"}, 780, 40, 0),
    ("spur_x05.stl", {"hole_type": "Hollow", "x": 0.5}, 780, 40, 0),
    ("spur_sq.stl", {"hole_type": "SQR", "SqrCR": 10.0}, 804, 0, 4),
    ("spur_hex.stl", {"hole_type": "HEX", "HexCR": 10.0}, 806, 0, 4),
    ("spur_cir.stl", {"hole_type": "CIR", "CirCR": 8.0}, 1100, 0, 0),
    (
        "spur_kw.stl",
        {
            "hole_type": "KW",
            "KwF_Bore": 10.0,
            "KwF_Width": 4.0,
            "KwF_B_plus_kwD": 12.0,
        },
        977,
        0,
        0,
    ),
)


@pytest.mark.parametrize(
    ("golden_name", "overrides", "cap_facets", "open_edges", "facet_tolerance"),
    SPUR_CASES,
)
def test_spur_matches_reference_golden(
    golden_dir: Path,
    golden_name: str,
    overrides: dict[str, Any],
    cap_facets: int,
    open_edges: int,
    facet_tolerance: int,
) -> None:
    params = dict(overrides)
    request = SpurRequest(
        gear_type="Spur",
        modulo=2.0,
        ap=20.0,
        z=20,
        height=10.0,
        x=params.pop("x", 0.0),
        **params,
    )

    mesh = generate_spur(request)

    assert_matches_golden(
        mesh,
        golden_dir / golden_name,
        expected_cap_facets=cap_facets,
        expected_open_edges=open_edges,
        facet_tolerance=facet_tolerance,
    )


async def _asgi_request(
    method: str, path: str, body: dict[str, Any] | None = None
) -> tuple[int, dict[str, str], bytes]:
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
        "headers": [(b"content-type", b"application/json")],
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
        "root_path": "",
    }
    await app(scope, receive, send)
    start = next(message for message in messages if message["type"] == "http.response.start")
    response_body = b"".join(
        message.get("body", b"")
        for message in messages
        if message["type"] == "http.response.body"
    )
    headers = {
        key.decode().lower(): value.decode()
        for key, value in start.get("headers", [])
    }
    return start["status"], headers, response_body


def test_health_endpoint_reports_ok() -> None:
    status, headers, body = asyncio.run(_asgi_request("GET", "/api/health"))

    assert status == 200
    assert headers["content-type"] == "application/json"
    assert json.loads(body) == {"status": "ok"}


def test_generate_endpoint_returns_spur_stl() -> None:
    status, headers, body = asyncio.run(
        _asgi_request(
            "POST",
            "/api/generate",
            {
                "gear_type": "Spur",
                "modulo": 2,
                "ap": 20,
                "z": 20,
                "height": 10,
                "x": 0,
                "hole_type": "Hollow",
            },
        )
    )

    assert status == 200
    assert headers["content-type"] == "application/octet-stream"
    assert headers["content-disposition"] == 'attachment; filename="spur-m2-z20-ap20-generatestl.com.stl"'
    assert body[:80].rstrip() == b"GSTL SPGM2.000Z20AP20.0H10.000|"


@pytest.mark.parametrize(
    ("overrides", "field"),
    (
        ({"modulo": 0.29}, "modulo"),
        ({"ap": 0.9}, "ap"),
        ({"z": 5}, "z"),
        ({"height": 0.0}, "height"),
        ({"hole_type": "SQR", "SqrCR": 17.0}, "SqrCR"),
        ({"hole_type": "HEX", "HexCR": 17.0}, "HexCR"),
        ({"hole_type": "CIR", "CirCR": 17.0}, "CirCR"),
        ({"hole_type": "KW", "KwF_Bore": 34.0}, "KwF_Bore"),
        (
            {
                "hole_type": "KW",
                "KwF_Bore": 10.0,
                "KwF_Width": 4.0,
                "KwF_B_plus_kwD": 22.0,
            },
            "KwF_B_plus_kwD",
        ),
        (
            {
                "hole_type": "KW",
                "KwF_Bore": 4.0,
                "KwF_Width": 4.0,
                "KwF_B_plus_kwD": 5.0,
            },
            "KwF_Bore",
        ),
        (
            {
                "hole_type": "KW",
                "KwF_Bore": 10.0,
                "KwF_Width": 16.0,
                "KwF_B_plus_kwD": 10.0,
            },
            "KwF_Width",
        ),
    ),
)
def test_generate_endpoint_rejects_invalid_spur_parameters(
    overrides: dict[str, Any], field: str
) -> None:
    body = {
        "gear_type": "Spur",
        "modulo": 2.0,
        "ap": 20.0,
        "z": 20,
        "height": 10.0,
        "x": 0.0,
        "hole_type": "Hollow",
    }
    body.update(overrides)

    status, _, response_body = asyncio.run(_asgi_request("POST", "/api/generate", body))

    assert status == 422
    assert field in response_body.decode()
