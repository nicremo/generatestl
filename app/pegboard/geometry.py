from __future__ import annotations

import math


GRID_SPACING = 24.0
PLATE_TRIM = 0.5
THREAD_PITCH = 4.0
BOARD_GROOVE_RADIUS = 8.665
BOARD_CREST_RADIUS = 6.813
PLAIN_HOLE_RADIUS = 8.3
SCREW_MAJOR_RADIUS = 7.911
SCREW_ROOT_RADIUS = 6.758
SCREW_THREAD_LENGTH = 8.0
HEAD_STANDARD_DIAMETER = 23.5
HEAD_STANDARD_HEIGHT = 12.0
HEAD_STANDARD_BASE_DIAMETER = 21.7
HEAD_STANDARD_CONE_HEIGHT = 1.0
HEAD_LOW_DIAMETER = 24.0
HEAD_LOW_HEIGHT = 8.0

SIDES_BY_RESOLUTION = {1: 48, 2: 72, 3: 96, 4: 144}


def trapezoid_profile(depth_units: float) -> list[tuple[float, float]]:
    delta = 0.5 * depth_units * math.tan(math.radians(15.0))
    return [
        (-0.25 - delta, -depth_units),
        (-0.25 + delta, 0.0),
        (0.25 - delta, 0.0),
        (0.25 + delta, -depth_units),
    ]


def board_size(count: int) -> float:
    return count * GRID_SPACING - PLATE_TRIM


def hole_centers(count: int) -> list[float]:
    return [(index - (count - 1) / 2.0) * GRID_SPACING for index in range(count)]


def board_borders(count: int) -> list[float]:
    centers = hole_centers(count)
    half = board_size(count) / 2.0
    borders = [-half]
    for index in range(count - 1):
        borders.append((centers[index] + centers[index + 1]) / 2.0)
    borders.append(half)
    return borders
