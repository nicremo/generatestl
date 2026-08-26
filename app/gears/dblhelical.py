from __future__ import annotations

from app.gears.helical import _generate_helical
from app.schemas import DblHelicalRequest


def generate_dblhelical(request: DblHelicalRequest) -> bytes:
    return _generate_helical(request, segment_count=12, double=True)
