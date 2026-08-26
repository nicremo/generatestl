from __future__ import annotations

import io
import zipfile

from app.gears.bevel import BRAND_SUFFIX, ZIP_README
from app.screws.nut import generate_screw_nut
from app.screws.rod import generate_screw_rod
from app.screws.washer import generate_washer


def screw_rod_filename(request) -> str:
    head = "" if request.head == "none" else f"-{request.head}"
    return (
        f"screw-d{request.d:g}-p{request.pitch:g}-{request.profile}{head}"
        f"-l{request.length:g}-{BRAND_SUFFIX}.stl"
    )


def screw_nut_filename(request) -> str:
    return (
        f"nut-d{request.d:g}-p{request.pitch:g}-{request.nut_shape}-{BRAND_SUFFIX}.stl"
    )


def washer_filename(request) -> str:
    return (
        f"washer-id{request.washer_id:g}-od{request.washer_od:g}-{BRAND_SUFFIX}.stl"
    )


def screw_set_filename(request) -> str:
    return f"screw-set-d{request.d:g}-p{request.pitch:g}-{BRAND_SUFFIX}.zip"


def build_screw_zip(request) -> bytes:
    files = (
        (screw_rod_filename(request), generate_screw_rod(request)),
        (screw_nut_filename(request), generate_screw_nut(request)),
        (washer_filename(request), generate_washer(request)),
        ("README.txt", ZIP_README.encode("utf-8")),
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for filename, contents in files:
            info = zipfile.ZipInfo(filename, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, contents)
    return output.getvalue()
