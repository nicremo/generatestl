from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.gears.dblhelical import generate_dblhelical
from app.gears.helical import generate_helical
from app.schemas import DblHelicalRequest, HelicalRequest

from conftest import assert_matches_golden, parse_binary_stl


HELICAL_CASES = (
    (
        "helical_cw.stl",
        {"CBClockWise": False, "HelicalSystem": "Radial"},
    ),
    (
        "helical_ccw.stl",
        {"CBClockWise": True, "HelicalSystem": "Radial"},
    ),
    (
        "helical_normal.stl",
        {"CBClockWise": True, "HelicalSystem": "Normal"},
    ),
)


@pytest.mark.parametrize(("golden_name", "overrides"), HELICAL_CASES)
def test_helical_matches_reference_golden(
    golden_dir: Path,
    golden_name: str,
    overrides: dict[str, Any],
) -> None:
    request = HelicalRequest(
        gear_type="Helical",
        modulo=2.0,
        ap=20.0,
        z=20,
        height=10.0,
        x=0.0,
        ah=15.0,
        hole_type="Hollow",
        **overrides,
    )

    mesh = generate_helical(request)

    assert_matches_golden(
        mesh,
        golden_dir / golden_name,
        expected_cap_facets=780,
        expected_open_edges=40,
    )


def _bore_sections_by_layer(
    mesh: bytes, bore_limit: float
) -> dict[float, frozenset[tuple[float, float]]]:
    parsed = parse_binary_stl(mesh)
    layers: dict[float, set[tuple[float, float]]] = {}
    for facet in parsed.facets:
        for x, y, z in facet.vertices:
            if (x * x + y * y) ** 0.5 <= bore_limit:
                layers.setdefault(round(z, 4), set()).add((round(x, 5), round(y, 5)))
    return {z: frozenset(points) for z, points in layers.items()}


@pytest.mark.parametrize(
    ("factory", "request_type"),
    (
        (generate_helical, "Helical"),
        (generate_dblhelical, "DblHelical"),
    ),
)
def test_bore_stays_straight_through_twist(factory, request_type) -> None:
    """A shaft bore must be a straight prism even though the teeth twist:
    the hole contour has to be identical on every extrusion layer."""
    request_class = HelicalRequest if request_type == "Helical" else DblHelicalRequest
    request = request_class(
        gear_type=request_type,
        modulo=2.0,
        ap=20.0,
        z=20,
        height=12.0,
        ah=20.0,
        hole_type="HEX",
        HexCR=5.0,
    )
    mesh = factory(request)
    layers = _bore_sections_by_layer(mesh, bore_limit=6.5)
    assert len(layers) >= 2
    reference = next(iter(layers.values()))
    assert all(points == reference for points in layers.values())


def test_double_helical_matches_reference_golden(golden_dir: Path) -> None:
    request = DblHelicalRequest(
        gear_type="DblHelical",
        modulo=2.0,
        ap=20.0,
        z=20,
        height=10.0,
        x=0.0,
        ah=15.0,
        CBClockWise=True,
        HelicalSystem="Radial",
        hole_type="Hollow",
    )

    mesh = generate_dblhelical(request)

    assert_matches_golden(
        mesh,
        golden_dir / "dblhelical.stl",
        expected_cap_facets=780,
        expected_open_edges=40,
    )
