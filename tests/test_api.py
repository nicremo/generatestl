from __future__ import annotations

import io
import zipfile

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)

CASES = (
    ("Spur", {"modulo": 2, "ap": 20, "z": 20, "height": 10, "hole_type": "None"}),
    ("Helical", {"modulo": 2, "ap": 20, "z": 20, "height": 10, "ah": 15, "hole_type": "Hollow"}),
    ("DblHelical", {"modulo": 2, "ap": 20, "z": 20, "height": 10, "ah": 15, "hole_type": "Hollow"}),
    ("IntSpur", {"modulo": 2, "ap": 20, "z": 20, "height": 10, "outDiam": 60}),
    ("IntHelical", {"modulo": 2, "ap": 20, "z": 20, "height": 10, "outDiam": 60, "ah": 15}),
    ("IntDblHelical", {"modulo": 2, "ap": 20, "z": 20, "height": 10, "outDiam": 60, "ah": 15}),
    ("Rack", {"modulo": 2, "ap": 20, "z": 15, "height": 10, "width": 120}),
    ("Bevel", {"modulo": 2, "ap": 20, "z": 20, "z2": 10}),
    ("Screw", {"display": "rod", "d": 12, "pitch": 1.5, "length": 30}),
    ("Bearing", {"rings": 2, "outer_diameter": 22, "bore_diameter": 8, "width": 7}),
    ("Pegboard", {"display": "board", "columns": 2, "rows": 2, "resolution": 1}),
    ("Box", {"display": "box"}),
    ("Grille", {"pattern": "hex"}),
)


def test_health_and_schema() -> None:
    assert client.get("/api/health").json() == {"status": "ok"}
    schema = client.get("/api/schema").json()
    assert set(schema["gear_types"]) == {case[0] for case in CASES}
    assert schema["choices"]["rack_length"] == ["TEETH", "DIST"]
    assert schema["choices"]["CBClockWise"] == [False, True]
    assert "gear_type" in schema["gear_types"]["Spur"]["required"]


def test_generate_roundtrip_for_every_gear_type() -> None:
    for gear_type, parameters in CASES:
        response = client.post("/api/generate", json={"gear_type": gear_type, **parameters})
        assert response.status_code == 200, response.text
        assert response.headers["content-type"] == "application/octet-stream"
        assert "attachment; filename=" in response.headers["content-disposition"]
        if gear_type == "Bevel":
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                assert archive.namelist() == [
                    "wheel-m2-z20-ap20-generatestl.com.stl",
                    "pinion-m2-z10-ap20-generatestl.com.stl",
                    "README.txt",
                ]
                assert all(
                    archive.read(name).startswith(b"GSTL ")
                    for name in archive.namelist()
                    if name.endswith(".stl")
                )
        else:
            assert response.content.startswith(b"GSTL ")
            if gear_type == "IntDblHelical":
                assert int.from_bytes(response.content[80:84], "little") == 29640


def test_generate_reports_validation_errors() -> None:
    invalid_payloads = (
        {"gear_type": "Spur", "modulo": 0.2, "ap": 20, "z": 20, "height": 10},
        {"gear_type": "Spur", "modulo": 2, "ap": 0, "z": 20, "height": 10},
        {"gear_type": "Spur", "modulo": 2, "ap": 20, "z": 5, "height": 10},
        {"gear_type": "Spur", "modulo": 2, "ap": 20, "z": 20, "height": 0},
        {"gear_type": "Spur", "modulo": 2, "ap": 20, "z": 20, "height": 10, "hole_type": "SQR", "SqrCR": 99},
        {"gear_type": "IntSpur", "modulo": 2, "ap": 20, "z": 20, "height": 10, "outDiam": 44},
        {"gear_type": "Rack", "modulo": 2, "ap": 20, "height": 10, "width": 12, "rack_length": "TEETH"},
        {"gear_type": "Rack", "modulo": 2, "ap": 20, "height": 10, "width": 12, "rack_length": "DIST"},
        {"gear_type": "Rack", "modulo": 2, "ap": 20, "height": 10, "width": 12, "rack_length": "DIST", "RackL": 20},
    )
    for payload in invalid_payloads:
        response = client.post("/api/generate", json=payload)
        assert response.status_code == 422
        assert response.json()["detail"]


def test_inspect_parses_a_generated_tag() -> None:
    generated = client.post("/api/generate", json={"gear_type": "Spur", "modulo": 2, "ap": 20, "z": 20, "height": 10})
    inspected = client.post("/api/inspect", content=generated.content, headers={"content-type": "application/octet-stream"})
    assert inspected.status_code == 200
    assert inspected.json()["module"] == 2
    assert inspected.json()["teeth"] == 20


def test_bevel_endpoint_accepts_independent_wheel_and_pinion_holes() -> None:
    response = client.post(
        "/api/generate",
        json={
            "gear_type": "Bevel",
            "modulo": 2,
            "ap": 20,
            "z": 20,
            "z2": 10,
            "wheel_hole_type": "SQR",
            "wheel_SqrCR": 5,
            "pinion_hole_type": "CIR",
            "pinion_CirCR": 2,
        },
    )
    assert response.status_code == 200, response.text
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert b"|SQR5.0000" in archive.read("wheel-m2-z20-ap20-generatestl.com.stl")[:80]
        assert b"|CIR2.0000" in archive.read("pinion-m2-z10-ap20-generatestl.com.stl")[:80]


def test_bevel_export_generates_locally_for_shared_holes() -> None:
    response = client.post(
        "/api/generate",
        json={
            "gear_type": "Bevel",
            "modulo": 2,
            "ap": 20,
            "z": 20,
            "z2": 10,
            "wheel_hole_type": "CIR",
            "pinion_hole_type": "CIR",
            "wheel_CirCR": 2,
            "pinion_CirCR": 2,
        },
    )

    assert response.status_code == 200, response.text
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.namelist() == [
            "wheel-m2-z20-ap20-generatestl.com.stl",
            "pinion-m2-z10-ap20-generatestl.com.stl",
            "README.txt",
        ]


def test_bevel_rejects_a_bore_that_does_not_fit_the_pinion_root() -> None:
    response = client.post(
        "/api/generate",
        json={
            "gear_type": "Bevel",
            "modulo": 2,
            "ap": 20,
            "z": 20,
            "z2": 10,
            "wheel_hole_type": "CIR",
            "pinion_hole_type": "CIR",
            "wheel_CirCR": 2,
            "pinion_CirCR": 6,
        },
    )

    assert response.status_code == 422
