from __future__ import annotations


def build_hole_suffix(
    hole_type: str,
    *,
    square_radius: float | None = None,
    hex_radius: float | None = None,
    circle_radius: float | None = None,
    keyway_bore: float | None = None,
    keyway_width: float | None = None,
    keyway_bore_plus_depth: float | None = None,
) -> str:
    if hole_type == "None":
        return ""
    if hole_type == "Hollow":
        return "|"
    if hole_type == "SQR" and square_radius is not None:
        return f"|SQR{square_radius:.4f}"
    if hole_type == "HEX" and hex_radius is not None:
        return f"|HEX{hex_radius:.4f}"
    if hole_type == "CIR" and circle_radius is not None:
        return f"|CIR{circle_radius:.4f}"
    if (
        hole_type == "KW"
        and keyway_bore is not None
        and keyway_width is not None
        and keyway_bore_plus_depth is not None
    ):
        return (
            f"|KWB{keyway_bore:.3f}"
            + f"KwW{keyway_width:.3f}"
            + f"BPKwD{keyway_bore_plus_depth:.3f}"
        )
    raise ValueError(f"Incomplete hole parameters for {hole_type}")


def build_spur_tag(
    modulo: float,
    pressure_angle: float,
    teeth: int,
    height: float,
    hole_type: str,
    **hole_parameters: float | None,
) -> str:
    tag = (
        f"GSTL SPGM{modulo:.3f}Z{teeth}"
        f"AP{pressure_angle:.1f}H{height:.3f}"
    )
    return tag + build_hole_suffix(hole_type, **hole_parameters)


def build_helical_tag(
    modulo: float,
    pressure_angle: float,
    teeth: int,
    helix_angle: float,
    height: float,
    hole_type: str,
    *,
    normal_system: bool,
    clockwise: bool,
    double: bool = False,
    **hole_parameters: float | None,
) -> str:
    system = "N" if normal_system else "R"
    gear_code = "DHG" if double else "HLG"
    signed_angle = abs(helix_angle) if clockwise else -abs(helix_angle)
    tagged_height = height / 2.0 if double else height
    tag = (
        f"GSTL {system}{gear_code}M{modulo:.3f}Z{teeth}"
        f"AP{pressure_angle:.1f}AH{signed_angle:.1f}H{tagged_height:.3f}"
    )
    return tag + build_hole_suffix(hole_type, **hole_parameters)


def build_internal_tag(
    gear_code: str,
    modulo: float,
    pressure_angle: float,
    teeth: int,
    height: float,
    outer_diameter: float,
    *,
    helix_angle: float | None = None,
    normal_system: bool = False,
    clockwise: bool = False,
    double: bool = False,
) -> str:
    system = ""
    if helix_angle is not None:
        system = "N" if normal_system else "R"
    tag = f"GSTL {system}{gear_code}M{modulo:.3f}Z{teeth}AP{pressure_angle:.1f}"
    if helix_angle is not None:
        signed = abs(helix_angle) if clockwise else -abs(helix_angle)
        tag += f"AH{signed:.1f}"
    tagged_height = height / 2 if double else height
    return tag + f"H{tagged_height:.3f}OD{outer_diameter:.3f}"


def build_rack_tag(
    modulo: float, pressure_angle: float, teeth: int, height: float, width: float
) -> str:
    return f"GSTL RCKM{modulo:.3f}Z{teeth}AP{pressure_angle:.1f}H{height:.3f}W{width:.3f}"


PROFILE_CODES = {
    "triangular": "TRI",
    "trapezoidal": "TRA",
    "acme": "ACM",
    "buttress": "BUT",
    "square": "SQU",
}
HEAD_CODES = {
    "hex": "HEX",
    "socket": "SOC",
    "button": "BTN",
    "pan": "PAN",
    "cheese": "CHE",
    "flat": "FLT",
}
DRIVE_CODES = {"hex": "HX", "torx": "TX"}
NUT_SHAPE_CODES = {"hex": "HEX", "square": "SQR", "round": "RND"}


def build_screw_rod_tag(
    diameter: float,
    pitch: float,
    profile: str,
    length: float,
    starts: int,
    *,
    left_handed: bool,
    head: str,
    head_diameter: float | None = None,
    head_height: float | None = None,
    drive: str = "none",
    drive_size: float | None = None,
) -> str:
    tag = (
        f"GSTL SRWD{diameter:.3f}P{pitch:.3f}{PROFILE_CODES[profile]}"
        f"L{length:.3f}S{starts}{'L' if left_handed else 'R'}"
    )
    if head != "none" and head_diameter is not None:
        tag += f"|{HEAD_CODES[head]}{head_diameter:.2f}K{(head_height or 0.0):.2f}"
        if drive != "none" and drive_size is not None:
            tag += f"{DRIVE_CODES[drive]}{drive_size:.2f}"
    return tag


def build_screw_nut_tag(
    diameter: float,
    pitch: float,
    profile: str,
    shape: str,
    width: float,
    thickness: float,
) -> str:
    return (
        f"GSTL SNUD{diameter:.3f}P{pitch:.3f}{PROFILE_CODES[profile]}"
        f"W{width:.3f}T{thickness:.3f}{NUT_SHAPE_CODES[shape]}"
    )


def build_washer_tag(inner_diameter: float, outer_diameter: float, height: float) -> str:
    return f"GSTL SWAI{inner_diameter:.3f}O{outer_diameter:.3f}T{height:.3f}"


def build_bearing_tag(
    rings: int, outer_diameter: float, bore_diameter: float, width: float, clearance: float
) -> str:
    return (
        f"GSTL BRG{rings}OD{outer_diameter:.3f}BD{bore_diameter:.3f}"
        f"W{width:.3f}C{clearance:.3f}"
    )


def build_pegboard_board_tag(columns: int, rows: int, thickness: float, *, threaded: bool) -> str:
    kind = "TH" if threaded else "PL"
    return f"GSTL PBB{columns}X{rows}T{thickness:.3f}{kind}"


def build_pegboard_screw_tag(style: str) -> str:
    return f"GSTL PBS{'STD' if style == 'standard' else 'LOW'}"


def build_box_tag(width: float, depth: float, height: float, wall: float, bottom: float) -> str:
    return f"GSTL BOXW{width:.3f}D{depth:.3f}H{height:.3f}S{wall:.3f}B{bottom:.3f}"


def build_box_lid_tag(
    width: float, depth: float, wall: float, thickness: float, lip: float, clearance: float
) -> str:
    return (
        f"GSTL BLDW{width:.3f}D{depth:.3f}S{wall:.3f}"
        f"T{thickness:.3f}L{lip:.3f}C{clearance:.3f}"
    )


GRILLE_PATTERN_CODES = {"slats": "SLT", "hex": "HEX", "circles": "CIR", "solid": "SOL"}


def build_grille_tag(
    shape: str, width: float, depth: float, thickness: float, pattern: str
) -> str:
    code = "RND" if shape == "round" else "RCT"
    return (
        f"GSTL GRL{code}W{width:.3f}D{depth:.3f}T{thickness:.3f}"
        f"{GRILLE_PATTERN_CODES[pattern]}"
    )


def build_bevel_tag(
    modulo: float,
    wheel_teeth: int,
    pinion_teeth: int,
    pressure_angle: float,
    hole_type: str = "Hollow",
    **hole_parameters: float | None,
) -> str:
    tag = f"GSTL SBGM{modulo:.3f}Zw{wheel_teeth}Zp{pinion_teeth}AP{pressure_angle:.1f}"
    return tag + build_hole_suffix(hole_type, **hole_parameters)
