from __future__ import annotations

from pathlib import Path

from app.gears.rack import generate_rack
from app.schemas import RackRequest

from conftest import _open_edge_count, assert_matches_golden, parse_binary_stl


def test_rack_matches_reference_golden(golden_dir: Path) -> None:
    request = RackRequest(
        gear_type="Rack",
        modulo=2.0,
        ap=20.0,
        z=15,
        height=10.0,
        width=120.0,
        rack_length="TEETH",
    )

    mesh = generate_rack(request)

    assert_matches_golden(
        mesh,
        golden_dir / "rack.stl",
        expected_cap_facets=88,
        expected_open_edges=0,
    )


def test_rack_distance_mode_uses_complete_teeth() -> None:
    request = RackRequest(
        gear_type="Rack",
        modulo=2.0,
        ap=20.0,
        height=10.0,
        width=12.0,
        rack_length="DIST",
        RackL=40.0,
    )

    mesh = parse_binary_stl(generate_rack(request))

    assert mesh.header.rstrip() == b"GSTL RCKM2.000Z6AP20.0H10.000W12.000"
    assert len(mesh.facets) == 140
    assert _open_edge_count(mesh) == 0
