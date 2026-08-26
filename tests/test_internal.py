from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from app.gears.internal import (
    generate_intdblhelical,
    generate_inthelical,
    generate_intspur,
)
from app.schemas import IntDblHelicalRequest, IntHelicalRequest, IntSpurRequest

from conftest import _open_edge_count, assert_matches_golden, parse_binary_stl


def test_internal_spur_matches_reference_golden(golden_dir: Path) -> None:
    request = IntSpurRequest(
        gear_type="IntSpur",
        modulo=2.0,
        ap=20.0,
        z=20,
        height=10.0,
        x=0.0,
        outDiam=60.0,
    )

    mesh = generate_intspur(request)

    assert_matches_golden(
        mesh,
        golden_dir / "intspur.stl",
        expected_cap_facets=1140,
        expected_open_edges=0,
    )


@pytest.mark.parametrize(
    (
        "gear_request",
        "generator",
        "expected_header",
        "expected_facets",
        "layers",
    ),
    (
        (
            IntHelicalRequest(
                gear_type="IntHelical",
                modulo=2.0,
                ap=20.0,
                z=20,
                height=10.0,
                x=0.0,
                outDiam=60.0,
                ah=15.0,
                CBClockWise=True,
                HelicalSystem="Radial",
            ),
            generate_inthelical,
            b"GSTL RIHGM2.000Z20AP20.0AH-15.0H10.000OD60.000",
            15960,
            7,
        ),
        (
            IntDblHelicalRequest(
                gear_type="IntDblHelical",
                modulo=2.0,
                ap=20.0,
                z=20,
                height=10.0,
                x=0.0,
                outDiam=60.0,
                ah=15.0,
                CBClockWise=True,
                HelicalSystem="Radial",
            ),
            generate_intdblhelical,
            b"GSTL RIDHM2.000Z20AP20.0AH-15.0H5.000OD60.000",
            29640,
            13,
        ),
        (
            IntHelicalRequest(
                gear_type="IntHelical",
                modulo=2.0,
                ap=20.0,
                z=20,
                height=10.0,
                x=0.5,
                outDiam=60.0,
                ah=15.0,
                CBClockWise=False,
                HelicalSystem="Normal",
            ),
            generate_inthelical,
            b"GSTL NIHGM2.000Z20AP20.0AH15.0H10.000OD60.000",
            15960,
            7,
        ),
    ),
)
def test_internal_helical_mesh_is_layered_and_watertight(
    gear_request: IntHelicalRequest | IntDblHelicalRequest,
    generator: Callable[[IntHelicalRequest | IntDblHelicalRequest], bytes],
    expected_header: bytes,
    expected_facets: int,
    layers: int,
) -> None:
    mesh = parse_binary_stl(generator(gear_request))

    assert mesh.header.rstrip() == expected_header
    assert len(mesh.facets) == expected_facets
    assert _open_edge_count(mesh) == 0
    assert (
        len(
            {
                round(vertex[2], 6)
                for facet in mesh.facets
                for vertex in facet.vertices
            }
        )
        == layers
    )
    assert sum(
        abs(abs(facet.normal[2]) - 1.0) < 1e-6 for facet in mesh.facets
    ) == 2280


@pytest.mark.parametrize(
    ("gear_request", "generator", "golden_name"),
    (
        (
            IntHelicalRequest(
                gear_type="IntHelical", modulo=2, ap=20, z=20, height=10,
                x=0, outDiam=60, ah=15, CBClockWise=False, HelicalSystem="Radial",
            ),
            generate_inthelical,
            "inthelical.stl",
        ),
        (
            IntDblHelicalRequest(
                gear_type="IntDblHelical", modulo=2, ap=20, z=20, height=10,
                x=0, outDiam=60, ah=15, CBClockWise=False, HelicalSystem="Radial",
            ),
            generate_intdblhelical,
            "intdblhelical.stl",
        ),
    ),
)
def test_internal_helical_matches_reference_golden(
    golden_dir: Path,
    gear_request: IntHelicalRequest | IntDblHelicalRequest,
    generator: Callable[[IntHelicalRequest | IntDblHelicalRequest], bytes],
    golden_name: str,
) -> None:
    assert_matches_golden(
        generator(gear_request),
        golden_dir / golden_name,
        expected_cap_facets=1140,
        expected_open_edges=0,
    )
