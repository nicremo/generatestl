from __future__ import annotations

import math


PROFILES = ("triangular", "trapezoidal", "acme", "buttress", "square")

_TRIANGULAR_DEPTH = math.cos(math.radians(30.0)) * 5.0 / 8.0
_TRIANGULAR_CREST = 1.0 / 8.0


def _symmetric_trapezoid(angle_degrees: float) -> list[tuple[float, float]]:
    depth = 0.5
    delta = 0.5 * depth * math.tan(math.radians(angle_degrees / 2.0))
    return [
        (-0.25 - delta, -depth),
        (-0.25 + delta, 0.0),
        (0.25 - delta, 0.0),
        (0.25 + delta, -depth),
    ]


def profile_points(profile: str) -> list[tuple[float, float]]:
    if profile == "triangular":
        depth = _TRIANGULAR_DEPTH
        half_base = depth / math.sqrt(3.0) + _TRIANGULAR_CREST / 2.0
        return [
            (-half_base, -depth),
            (-_TRIANGULAR_CREST / 2.0, 0.0),
            (_TRIANGULAR_CREST / 2.0, 0.0),
            (half_base, -depth),
        ]
    if profile == "trapezoidal":
        return _symmetric_trapezoid(30.0)
    if profile == "acme":
        return _symmetric_trapezoid(29.0)
    if profile == "square":
        return _symmetric_trapezoid(0.1)
    if profile == "buttress":
        return [
            (-7.0 / 16.0, -0.75),
            (5.0 / 16.0, 0.0),
            (7.0 / 16.0, 0.0),
            (7.0 / 16.0, -0.75),
            (0.5, -0.77),
        ]
    raise ValueError(f"profile: unsupported thread profile {profile!r}")


def profile_depth(profile: str) -> float:
    return -min(y for _, y in profile_points(profile))
