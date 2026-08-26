from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any

import pytest

from app.gears.bevel import build_bevel_zip, generate_bevel
from app.schemas import BevelRequest

from conftest import assert_matches_golden, parse_binary_stl


BEVEL_HOLE_CASES = (
    ("none", {"wheel_hole_type": "None"}, 100, 0, 0),
    ("sqr", {"wheel_hole_type": "SQR", "wheel_SqrCR": 5.0}, 134, 160, 2),
    ("hex", {"wheel_hole_type": "HEX", "wheel_HexCR": 5.0}, 136, 160, 2),
    ("cir", {"wheel_hole_type": "CIR", "wheel_CirCR": 4.0}, 430, 160, 0),
    (
        "kw",
        {
            "wheel_hole_type": "KW",
            "wheel_KwF_Bore": 6.0,
            "wheel_KwF_Width": 2.0,
            "wheel_KwF_B_plus_kwD": 7.0,
        },
        313,
        160,
        0,
    ),
)


def test_bevel_pair_matches_reference_golden(golden_dir: Path) -> None:
    request = BevelRequest(
        gear_type="Bevel",
        modulo=2.0,
        ap=20.0,
        z=20,
        z2=10,
        wheel_hole_type="Hollow",
        pinion_hole_type="Hollow",
    )

    wheel, pinion = generate_bevel(request)

    assert_matches_golden(
        wheel,
        golden_dir / "bevel" / "bevel_wheel_m2_ap20_z20.stl",
        expected_cap_facets=110,
        expected_open_edges=160,
    )
    assert_matches_golden(
        pinion,
        golden_dir / "bevel" / "bevel_pinion_m2_ap20_z10.stl",
        expected_cap_facets=55,
        expected_open_edges=80,
    )


@pytest.mark.parametrize(
    (
        "golden_suffix",
        "wheel_hole_parameters",
        "wheel_cap_facets",
        "wheel_open_edges",
        "wheel_facet_tolerance",
    ),
    BEVEL_HOLE_CASES,
)
def test_bevel_wheel_holes_match_reference_golden(
    golden_dir: Path,
    golden_suffix: str,
    wheel_hole_parameters: dict[str, Any],
    wheel_cap_facets: int,
    wheel_open_edges: int,
    wheel_facet_tolerance: int,
) -> None:
    request = BevelRequest(
        gear_type="Bevel",
        modulo=2.0,
        ap=20.0,
        z=20,
        z2=10,
        pinion_hole_type="Hollow",
        **wheel_hole_parameters,
    )

    wheel, pinion = generate_bevel(request)

    assert_matches_golden(
        wheel,
        golden_dir
        / "bevel"
        / f"bevel_wheel_m2_ap20_z20_{golden_suffix}.stl",
        expected_cap_facets=wheel_cap_facets,
        expected_open_edges=wheel_open_edges,
        facet_tolerance=wheel_facet_tolerance,
    )
    assert_matches_golden(
        pinion,
        golden_dir / "bevel" / "bevel_pinion_m2_ap20_z10.stl",
        expected_cap_facets=55,
        expected_open_edges=80,
    )


def test_bevel_pair_is_parametric_and_zip_names_are_stable() -> None:
    request = BevelRequest(
        gear_type="Bevel",
        modulo=1.5,
        ap=25.0,
        z=16,
        z2=12,
    )

    wheel, pinion = generate_bevel(request)
    wheel_mesh = parse_binary_stl(wheel)
    pinion_mesh = parse_binary_stl(pinion)

    assert wheel_mesh.header.rstrip() == b"GSTL SBGM1.500Zw16Zp12AP25.0|"
    assert pinion_mesh.header.rstrip() == b"GSTL SBGM1.500Zw12Zp16AP25.0|"
    assert len(wheel_mesh.facets) == 154 * 16
    assert len(pinion_mesh.facets) == 154 * 12
    assert all(facet.normal != (0.0, 0.0, 0.0) for facet in wheel_mesh.facets)
    assert all(facet.normal != (0.0, 0.0, 0.0) for facet in pinion_mesh.facets)

    archive_bytes = build_bevel_zip(
        wheel,
        pinion,
        modulo=request.modulo,
        pressure_angle=request.ap,
        wheel_teeth=request.z,
        pinion_teeth=request.z2,
    )
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        assert archive.namelist() == [
            "wheel-m1.5-z16-ap25-generatestl.com.stl",
            "pinion-m1.5-z12-ap25-generatestl.com.stl",
            "README.txt",
        ]
        assert archive.read(archive.namelist()[0]) == wheel
        assert archive.read(archive.namelist()[1]) == pinion
        assert b"generatestl.com" in archive.read("README.txt")
