from __future__ import annotations

import re
import struct
from os import getenv
from typing import Any, TypeAlias

from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import ValidationError

from app.gears.bevel import build_bevel_zip, generate_bevel
from app.gears.dblhelical import generate_dblhelical
from app.gears.helical import generate_helical
from app.gears.internal import generate_intdblhelical, generate_inthelical, generate_intspur
from app.gears.rack import generate_rack
from app.gears.spur import generate_spur
from app.bearings import generate_bearing
from app.boxes import build_box_zip, generate_box, generate_box_lid
from app.boxes.box import box_filename, box_set_filename, lid_filename
from app.grilles import generate_grille
from app.grilles.grille import grille_filename
from app.pegboard import build_pegboard_zip, generate_pegboard_board, generate_pegboard_screw
from app.pegboard.bundle import pegboard_board_filename, pegboard_screw_filename, pegboard_set_filename
from app.schemas import BearingRequest, BevelRequest, BoxRequest, DblHelicalRequest, GrilleRequest, HelicalRequest, IntDblHelicalRequest, IntHelicalRequest, IntSpurRequest, PegboardRequest, RackRequest, ScrewRequest, SpurRequest
from app.screws import build_screw_zip, generate_screw_nut, generate_screw_rod, generate_washer
from app.screws.bundle import screw_nut_filename, screw_rod_filename, screw_set_filename, washer_filename
from app.tag import DRIVE_CODES, GRILLE_PATTERN_CODES, HEAD_CODES, NUT_SHAPE_CODES, PROFILE_CODES


GearRequest: TypeAlias = SpurRequest | HelicalRequest | DblHelicalRequest | IntSpurRequest | IntHelicalRequest | IntDblHelicalRequest | RackRequest | BevelRequest | ScrewRequest | BearingRequest | PegboardRequest | BoxRequest | GrilleRequest
REQUEST_MODELS: dict[str, type[GearRequest]] = {
    "Spur": SpurRequest, "Helical": HelicalRequest, "DblHelical": DblHelicalRequest,
    "IntSpur": IntSpurRequest, "IntHelical": IntHelicalRequest,
    "IntDblHelical": IntDblHelicalRequest, "Rack": RackRequest, "Bevel": BevelRequest,
    "Screw": ScrewRequest, "Bearing": BearingRequest, "Pegboard": PegboardRequest,
    "Box": BoxRequest, "Grille": GrilleRequest,
}
BRAND_SUFFIX = "generatestl.com"

app = FastAPI(title="GenerateSTL Backend")
_cors_origins = tuple(
    origin.strip()
    for origin in getenv("GENERATESTL_CORS_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(_cors_origins),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


def _parse_request(payload: dict[str, Any]) -> GearRequest:
    model = REQUEST_MODELS.get(payload.get("gear_type"))
    if model is None:
        raise HTTPException(422, detail="gear_type: unsupported gear type")
    try:
        return model.model_validate(payload)
    except ValidationError as error:
        raise HTTPException(
            422,
            detail=error.errors(
                include_url=False,
                include_context=False,
                include_input=False,
            ),
        ) from error


def _filename(request: GearRequest) -> str:
    if isinstance(request, BearingRequest):
        return (
            f"bearing-{request.rings}ring-od{request.outer_diameter:g}"
            f"-bd{request.bore_diameter:g}-w{request.width:g}-{BRAND_SUFFIX}.stl"
        )
    if isinstance(request, PegboardRequest):
        if request.display == "board":
            return pegboard_board_filename(request)
        if request.display == "screw":
            return pegboard_screw_filename(request)
        return pegboard_set_filename(request)
    if isinstance(request, BoxRequest):
        if request.display == "box":
            return box_filename(request)
        if request.display == "lid":
            return lid_filename(request)
        return box_set_filename(request)
    if isinstance(request, GrilleRequest):
        return grille_filename(request)
    if isinstance(request, ScrewRequest):
        if request.display == "rod":
            return screw_rod_filename(request)
        if request.display == "nut":
            return screw_nut_filename(request)
        if request.display == "washer":
            return washer_filename(request)
        return screw_set_filename(request)
    module, angle = f"{request.modulo:g}", f"{request.ap:g}"
    if isinstance(request, BevelRequest):
        return f"bevel-pair-m{module}-zw{request.z}-zp{request.z2}-ap{angle}-{BRAND_SUFFIX}.zip"
    if isinstance(request, RackRequest):
        return f"rack-m{module}-z{request.teeth}-ap{angle}-{BRAND_SUFFIX}.stl"
    if isinstance(request, IntDblHelicalRequest):
        return f"internal-double-helical-m{module}-z{request.z}-ap{angle}-ha{request.ah:g}-od{request.outDiam:g}-{BRAND_SUFFIX}.stl"
    if isinstance(request, IntHelicalRequest):
        return f"internal-helical-m{module}-z{request.z}-ap{angle}-ha{request.ah:g}-od{request.outDiam:g}-{BRAND_SUFFIX}.stl"
    if isinstance(request, IntSpurRequest):
        return f"internal-spur-m{module}-z{request.z}-ap{angle}-od{request.outDiam:g}-{BRAND_SUFFIX}.stl"
    if isinstance(request, DblHelicalRequest):
        return f"double-helical-m{module}-z{request.z}-ap{angle}-ha{request.ah:g}-{BRAND_SUFFIX}.stl"
    if isinstance(request, HelicalRequest):
        return f"helical-m{module}-z{request.z}-ap{angle}-ha{request.ah:g}-{BRAND_SUFFIX}.stl"
    return f"spur-m{module}-z{request.z}-ap{angle}-{BRAND_SUFFIX}.stl"


def _generate(request: GearRequest) -> bytes:
    if isinstance(request, BearingRequest):
        return generate_bearing(request)
    if isinstance(request, PegboardRequest):
        if request.display == "board": return generate_pegboard_board(request)
        if request.display == "screw": return generate_pegboard_screw(request)
        return build_pegboard_zip(request)
    if isinstance(request, BoxRequest):
        if request.display == "box": return generate_box(request)
        if request.display == "lid": return generate_box_lid(request)
        return build_box_zip(request)
    if isinstance(request, GrilleRequest):
        return generate_grille(request)
    if isinstance(request, ScrewRequest):
        if request.display == "rod": return generate_screw_rod(request)
        if request.display == "nut": return generate_screw_nut(request)
        if request.display == "washer": return generate_washer(request)
        return build_screw_zip(request)
    if isinstance(request, SpurRequest): return generate_spur(request)
    if isinstance(request, HelicalRequest): return generate_helical(request)
    if isinstance(request, DblHelicalRequest): return generate_dblhelical(request)
    if isinstance(request, IntDblHelicalRequest): return generate_intdblhelical(request)
    if isinstance(request, IntSpurRequest): return generate_intspur(request)
    if isinstance(request, IntHelicalRequest): return generate_inthelical(request)
    if isinstance(request, RackRequest): return generate_rack(request)
    wheel, pinion = generate_bevel(request)
    return build_bevel_zip(wheel, pinion, modulo=request.modulo, pressure_angle=request.ap, wheel_teeth=request.z, pinion_teeth=request.z2)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/schema")
def schema() -> dict[str, Any]:
    return {
        "gear_types": {gear_type: model.model_json_schema() for gear_type, model in REQUEST_MODELS.items()},
        "choices": {"hole_type": ["None", "Hollow", "SQR", "HEX", "CIR", "KW"], "HelicalSystem": ["Radial", "Normal"], "CBClockWise": [False, True], "rack_length": ["TEETH", "DIST"]},
    }


@app.post("/api/generate", response_class=Response)
def generate(payload: dict[str, Any] = Body(...)) -> Response:
    request = _parse_request(payload)
    try:
        mesh = _generate(request)
    except ValueError as error:
        raise HTTPException(422, detail=str(error)) from error
    return Response(
        content=mesh,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{_filename(request)}"'},
    )


@app.post("/api/inspect")
def inspect(stl: bytes = Body(..., media_type="application/octet-stream")) -> dict[str, Any]:
    if len(stl) < 84:
        raise HTTPException(422, detail="STL must contain an 80-byte header")
    tag = stl[:80].decode("ascii", "replace").rstrip()
    if not tag.startswith("GSTL "):
        raise HTTPException(422, detail="STL header does not contain a GSTL tag")
    facet_count = struct.unpack_from("<I", stl, 80)[0]
    if len(stl) != 84 + facet_count * 50:
        raise HTTPException(422, detail="invalid binary STL facet length")
    def number(pattern: str) -> float | None:
        match = re.search(pattern, tag)
        return float(match.group(1)) if match else None
    screw = _inspect_screw_tag(tag, facet_count)
    if screw is not None:
        return screw
    part = _inspect_part_tag(tag, facet_count)
    if part is not None:
        return part
    match = re.search(r"(?<!w)Z(\d+)", tag)
    return {"tag": tag, "gear_code": tag.split("M", 1)[0].removeprefix("GSTL "), "module": number(r"M(-?\d+(?:\.\d+)?)"), "pressure_angle": number(r"AP(-?\d+(?:\.\d+)?)"), "height": number(r"H(-?\d+(?:\.\d+)?)"), "teeth": int(match.group(1)) if match else None, "helix_angle": number(r"AH(-?\d+(?:\.\d+)?)"), "outer_diameter": number(r"OD(-?\d+(?:\.\d+)?)"), "facets": facet_count}


_PROFILE_BY_CODE = {code: name for name, code in PROFILE_CODES.items()}
_HEAD_BY_CODE = {code: name for name, code in HEAD_CODES.items()}
_DRIVE_BY_CODE = {code: name for name, code in DRIVE_CODES.items()}
_NUT_SHAPE_BY_CODE = {code: name for name, code in NUT_SHAPE_CODES.items()}


def _inspect_screw_tag(tag: str, facet_count: int) -> dict[str, Any] | None:
    base: dict[str, Any] = {
        "tag": tag, "facets": facet_count, "module": None, "pressure_angle": None,
        "height": None, "teeth": None, "helix_angle": None, "outer_diameter": None,
    }
    rod = re.match(
        r"GSTL SRWD([\d.]+)P([\d.]+)([A-Z]{3})L([\d.]+)S(\d)([LR])"
        r"(?:\|([A-Z]{3})([\d.]+)K([\d.]+)(?:(HX|TX)([\d.]+))?)?$",
        tag,
    )
    if rod:
        head_code = rod.group(7)
        drive_code = rod.group(10)
        return base | {
            "gear_code": "SRW",
            "diameter": float(rod.group(1)),
            "pitch": float(rod.group(2)),
            "profile": _PROFILE_BY_CODE.get(rod.group(3)),
            "length": float(rod.group(4)),
            "starts": int(rod.group(5)),
            "left_handed": rod.group(6) == "L",
            "head": _HEAD_BY_CODE.get(head_code, "none") if head_code else "none",
            "head_diameter": float(rod.group(8)) if rod.group(8) else None,
            "head_height": float(rod.group(9)) if rod.group(9) else None,
            "drive": _DRIVE_BY_CODE.get(drive_code, "none") if drive_code else "none",
            "drive_size": float(rod.group(11)) if rod.group(11) else None,
        }
    nut = re.match(
        r"GSTL SNUD([\d.]+)P([\d.]+)([A-Z]{3})W([\d.]+)T([\d.]+)(HEX|SQR|RND)$", tag
    )
    if nut:
        return base | {
            "gear_code": "SNU",
            "diameter": float(nut.group(1)),
            "pitch": float(nut.group(2)),
            "profile": _PROFILE_BY_CODE.get(nut.group(3)),
            "nut_width": float(nut.group(4)),
            "nut_thickness": float(nut.group(5)),
            "nut_shape": _NUT_SHAPE_BY_CODE.get(nut.group(6)),
        }
    washer = re.match(r"GSTL SWAI([\d.]+)O([\d.]+)T([\d.]+)$", tag)
    if washer:
        return base | {
            "gear_code": "SWA",
            "washer_id": float(washer.group(1)),
            "washer_od": float(washer.group(2)),
            "washer_height": float(washer.group(3)),
        }
    return None


_GRILLE_PATTERN_BY_CODE = {code: name for name, code in GRILLE_PATTERN_CODES.items()}


def _inspect_part_tag(tag: str, facet_count: int) -> dict[str, Any] | None:
    base: dict[str, Any] = {
        "tag": tag, "facets": facet_count, "module": None, "pressure_angle": None,
        "height": None, "teeth": None, "helix_angle": None, "outer_diameter": None,
    }
    bearing = re.match(r"GSTL BRG([23])OD([\d.]+)BD([\d.]+)W([\d.]+)C([\d.]+)$", tag)
    if bearing:
        return base | {
            "gear_code": "BRG",
            "rings": int(bearing.group(1)),
            "bearing_od": float(bearing.group(2)),
            "bearing_bd": float(bearing.group(3)),
            "bearing_width": float(bearing.group(4)),
            "bearing_clearance": float(bearing.group(5)),
        }
    board = re.match(r"GSTL PBB(\d+)X(\d+)T([\d.]+)(TH|PL)$", tag)
    if board:
        return base | {
            "gear_code": "PBB",
            "columns": int(board.group(1)),
            "rows": int(board.group(2)),
            "thickness": float(board.group(3)),
            "threaded": board.group(4) == "TH",
        }
    screw = re.match(r"GSTL PBS(STD|LOW)$", tag)
    if screw:
        return base | {
            "gear_code": "PBS",
            "screw_style": "standard" if screw.group(1) == "STD" else "lowprofile",
        }
    box = re.match(r"GSTL BOXW([\d.]+)D([\d.]+)H([\d.]+)S([\d.]+)B([\d.]+)$", tag)
    if box:
        return base | {
            "gear_code": "BOX",
            "box_width": float(box.group(1)),
            "box_depth": float(box.group(2)),
            "box_height": float(box.group(3)),
            "wall": float(box.group(4)),
            "bottom": float(box.group(5)),
        }
    lid = re.match(
        r"GSTL BLDW([\d.]+)D([\d.]+)S([\d.]+)T([\d.]+)L([\d.]+)C([\d.]+)$", tag
    )
    if lid:
        return base | {
            "gear_code": "BLD",
            "box_width": float(lid.group(1)),
            "box_depth": float(lid.group(2)),
            "wall": float(lid.group(3)),
            "lid_thickness": float(lid.group(4)),
            "lip_height": float(lid.group(5)),
            "lid_clearance": float(lid.group(6)),
        }
    grille = re.match(
        r"GSTL GRL(RCT|RND)W([\d.]+)D([\d.]+)T([\d.]+)(SLT|HEX|CIR|SOL)$", tag
    )
    if grille:
        return base | {
            "gear_code": "GRL",
            "shape": "round" if grille.group(1) == "RND" else "rect",
            "grille_width": float(grille.group(2)),
            "grille_depth": float(grille.group(3)),
            "thickness": float(grille.group(4)),
            "pattern": _GRILLE_PATTERN_BY_CODE[grille.group(5)],
        }
    return None
