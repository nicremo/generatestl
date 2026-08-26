from __future__ import annotations

import io
import zipfile

from app.gears.bevel import BRAND_SUFFIX, ZIP_README
from app.pegboard.board import generate_pegboard_board
from app.pegboard.screw import generate_pegboard_screw


def pegboard_board_filename(request) -> str:
    kind = "thread" if request.threaded else "plain"
    return (
        f"pegboard-board-{request.columns}x{request.rows}-t{request.thickness:g}"
        f"-{kind}-{BRAND_SUFFIX}.stl"
    )


def pegboard_screw_filename(request) -> str:
    return f"pegboard-screw-{request.screw_style}-{BRAND_SUFFIX}.stl"


def pegboard_set_filename(request) -> str:
    return f"pegboard-set-{request.columns}x{request.rows}-{BRAND_SUFFIX}.zip"


def build_pegboard_zip(request) -> bytes:
    files = (
        (pegboard_board_filename(request), generate_pegboard_board(request)),
        (pegboard_screw_filename(request), generate_pegboard_screw(request)),
        ("README.txt", ZIP_README.encode("utf-8")),
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for filename, contents in files:
            info = zipfile.ZipInfo(filename, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, contents)
    return output.getvalue()
