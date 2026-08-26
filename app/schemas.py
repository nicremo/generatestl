from __future__ import annotations

import math
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ExternalGearRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    modulo: float = Field(ge=0.30, le=75)
    ap: float = Field(ge=1.0, le=35)
    z: int = Field(ge=6, le=150)
    height: float = Field(ge=0.01, le=400)
    x: float = Field(default=0.0, ge=-1, le=1)
    hole_type: Literal["None", "Hollow", "SQR", "HEX", "CIR", "KW"] = "None"
    SqrCR: float | None = Field(default=None, gt=0)
    HexCR: float | None = Field(default=None, gt=0)
    CirCR: float | None = Field(default=None, gt=0)
    KwF_Bore: float | None = Field(default=None, gt=0)
    KwF_Width: float | None = Field(default=None, gt=0)
    KwF_B_plus_kwD: float | None = Field(default=None, gt=0)

    @property
    def polygon_radius(self) -> float:
        pitch_radius = self.modulo * self.z / 2.0
        root_radius = pitch_radius - 1.25 * self.modulo + self.x * self.modulo
        return root_radius - 0.5

    @model_validator(mode="after")
    def validate_hole(self) -> Self:
        polygon_radius = self.polygon_radius
        if polygon_radius <= 0:
            raise ValueError("x: radiopoligono must be greater than 0")

        radius_fields = {
            "SQR": ("SqrCR", self.SqrCR),
            "HEX": ("HexCR", self.HexCR),
            "CIR": ("CirCR", self.CirCR),
        }
        if self.hole_type in radius_fields:
            field_name, radius = radius_fields[self.hole_type]
            if radius is None:
                raise ValueError(f"{field_name}: required for {self.hole_type}")
            if radius >= polygon_radius:
                raise ValueError(
                    f"{field_name}: must be smaller than radiopoligono"
                )

        if self.hole_type != "KW":
            return self

        values = {
            "KwF_Bore": self.KwF_Bore,
            "KwF_Width": self.KwF_Width,
            "KwF_B_plus_kwD": self.KwF_B_plus_kwD,
        }
        if self.KwF_Bore is not None and self.KwF_Bore / 2.0 >= polygon_radius:
            raise ValueError("KwF_Bore: Bore/2 must be smaller than radiopoligono")
        missing = [name for name, value in values.items() if value is None]
        if missing:
            raise ValueError(f"{', '.join(missing)}: required for KW")

        bore = self.KwF_Bore
        width = self.KwF_Width
        bore_plus_depth = self.KwF_B_plus_kwD
        assert bore is not None and width is not None and bore_plus_depth is not None

        radius = bore / 2.0
        protrusion = bore_plus_depth - radius
        if protrusion >= polygon_radius:
            raise ValueError(
                "KwF_B_plus_kwD: BPKwD - Bore/2 must be smaller than radiopoligono"
            )
        if bore <= width:
            raise ValueError("KwF_Bore and KwF_Width: Bore must be greater than width")
        corner_radius = math.sqrt(protrusion**2 + width**2)
        limit = min(
            polygon_radius,
            polygon_radius * math.cos(math.pi / self.z),
        )
        if corner_radius >= limit:
            raise ValueError(
                "KwF_Width and KwF_B_plus_kwD: keyway corner must be inside apothem"
            )
        return self


class SpurRequest(ExternalGearRequest):
    gear_type: Literal["Spur"]


class HelicalRequest(ExternalGearRequest):
    gear_type: Literal["Helical"]
    ah: float = Field(ge=0, le=45)
    CBClockWise: bool = True
    HelicalSystem: Literal["Radial", "Normal"] = "Radial"

    @property
    def polygon_radius(self) -> float:
        transverse_modulo = (
            self.modulo
            if self.HelicalSystem == "Radial"
            else self.modulo / math.cos(math.radians(self.ah))
        )
        pitch_radius = transverse_modulo * self.z / 2.0
        root_radius = pitch_radius - 1.25 * self.modulo + self.x * self.modulo
        return root_radius - 0.5


class DblHelicalRequest(ExternalGearRequest):
    gear_type: Literal["DblHelical"]
    ah: float = Field(ge=0, le=45)
    CBClockWise: bool = True
    HelicalSystem: Literal["Radial", "Normal"] = "Radial"

    @property
    def polygon_radius(self) -> float:
        transverse_modulo = (
            self.modulo
            if self.HelicalSystem == "Radial"
            else self.modulo / math.cos(math.radians(self.ah))
        )
        pitch_radius = transverse_modulo * self.z / 2.0
        root_radius = pitch_radius - 1.25 * self.modulo + self.x * self.modulo
        return root_radius - 0.5


class InternalGearRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    modulo: float = Field(ge=0.30, le=75)
    ap: float = Field(ge=1.0, le=35)
    z: int = Field(ge=6, le=150)
    height: float = Field(ge=0.01, le=400)
    x: float = Field(default=0.0, ge=-1, le=1)
    outDiam: float = Field(gt=0, le=1500)

    def transverse_modulo(self) -> float:
        return self.modulo

    @model_validator(mode="after")
    def validate_outer_diameter(self) -> Self:
        minimum = self.transverse_modulo() * self.z + 2 * self.modulo + 0.05
        if self.outDiam <= minimum:
            raise ValueError(f"outDiam: must be greater than {minimum:.3f}")
        return self


class IntSpurRequest(InternalGearRequest):
    gear_type: Literal["IntSpur"]


class IntHelicalRequest(InternalGearRequest):
    gear_type: Literal["IntHelical"]
    ah: float = Field(ge=0, le=45)
    CBClockWise: bool = True
    HelicalSystem: Literal["Radial", "Normal"] = "Radial"

    def transverse_modulo(self) -> float:
        if self.HelicalSystem == "Normal":
            return self.modulo / math.cos(math.radians(self.ah))
        return self.modulo


class IntDblHelicalRequest(IntHelicalRequest):
    gear_type: Literal["IntDblHelical"]


class RackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gear_type: Literal["Rack"]
    modulo: float = Field(ge=0.30, le=75)
    ap: float = Field(ge=1.0, le=35)
    z: int | None = Field(default=None, ge=6, le=150)
    height: float = Field(ge=0.01, le=400)
    width: float = Field(gt=0, le=999)
    rack_length: Literal["TEETH", "DIST"] = "TEETH"
    RackL: float | None = Field(default=None, gt=0, le=999)

    @model_validator(mode="after")
    def validate_length(self) -> Self:
        if self.rack_length == "TEETH" and self.z is None:
            raise ValueError("z: required when rack_length is TEETH")
        if self.rack_length == "DIST" and self.RackL is None:
            raise ValueError("RackL: required when rack_length is DIST")
        if self.rack_length == "DIST" and self.RackL is not None:
            if int(self.RackL / (math.pi * self.modulo)) < 6:
                raise ValueError("RackL: must resolve to at least 6 teeth")
        return self

    @property
    def teeth(self) -> int:
        if self.rack_length == "TEETH":
            assert self.z is not None
            return self.z
        assert self.RackL is not None
        return int(self.RackL / (math.pi * self.modulo))


class ScrewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gear_type: Literal["Screw"]
    display: Literal["rod", "nut", "washer", "all"] = "all"
    d: float = Field(ge=1.0, le=100.0)
    pitch: float = Field(ge=0.1, le=20.0)
    profile: Literal["triangular", "trapezoidal", "acme", "buttress", "square"] = "triangular"
    starts: int = Field(default=1, ge=1, le=6)
    length: float = Field(default=16.0, ge=2.0, le=400.0)
    blunt_start: Literal["none", "top", "bottom", "both"] = "both"
    end_length: float = Field(default=0.0, ge=0.0, le=200.0)
    left_handed: bool = False
    rod_bevel: Literal["none", "top", "bottom", "both"] = "none"
    undersize: float = Field(default=0.0, ge=0.0, le=1.0)
    head: Literal["none", "hex", "socket", "button", "pan", "cheese", "flat"] = "none"
    head_diameter: float | None = Field(default=None, gt=0.0, le=200.0)
    head_height: float | None = Field(default=None, gt=0.0, le=100.0)
    drive: Literal["none", "hex", "torx"] = "none"
    drive_size: float | None = Field(default=None, gt=0.0, le=100.0)
    drive_depth: float | None = Field(default=None, gt=0.0, le=100.0)
    nut_shape: Literal["hex", "square", "round"] = "hex"
    nut_width: float | None = Field(default=None, gt=0.0, le=300.0)
    nut_thickness: float | None = Field(default=None, ge=0.5, le=200.0)
    nut_bevel: Literal["auto", "none", "inside", "outside", "both"] = "auto"
    nut_chamfer: float = Field(default=0.2, ge=0.0, le=0.25)
    nut_clearance: float = Field(default=0.12, ge=0.0, le=0.25)
    nut_flush: bool = False
    washer_id: float | None = Field(default=None, gt=0.0, le=200.0)
    washer_od: float | None = Field(default=None, gt=0.0, le=300.0)
    washer_height: float | None = Field(default=None, ge=0.1, le=50.0)
    washer_chamfer: float = Field(default=0.0, ge=0.0, le=1.0)
    resolution: int = Field(default=3, ge=1, le=4)

    @property
    def thread_depth(self) -> float:
        depth_units = {
            "triangular": math.cos(math.radians(30.0)) * 5.0 / 8.0,
            "trapezoidal": 0.5,
            "acme": 0.5,
            "square": 0.5,
            "buttress": 0.77,
        }[self.profile]
        return depth_units * self.pitch

    @property
    def root_radius(self) -> float:
        return (self.d - self.undersize) / 2.0 - self.thread_depth

    @model_validator(mode="after")
    def validate_screw(self) -> Self:
        major_radius = (self.d - self.undersize) / 2.0
        if self.root_radius < max(0.2, 0.3 * major_radius):
            raise ValueError("pitch: thread too deep for this diameter")

        lead = self.pitch * self.starts
        needs_rod = self.display in ("rod", "all")
        needs_nut = self.display in ("nut", "all")
        needs_washer = self.display in ("washer", "all")

        if needs_rod:
            junction = 0.0
            if self.head == "flat":
                if self.head_diameter is None:
                    raise ValueError("head_diameter: required for flat head")
                junction = self.head_diameter / 2.0 - self.root_radius
                if junction <= 0.2:
                    raise ValueError("head_diameter: must be larger than the thread core")
            elif self.head != "none":
                if self.head_diameter is None or self.head_height is None:
                    raise ValueError("head_diameter and head_height: required for this head")
                if self.head_diameter <= (self.d - self.undersize) * 1.05:
                    raise ValueError("head_diameter: must be larger than the thread")
            threaded = self.length - junction - self.end_length
            if self.end_length >= self.length / 2.0:
                raise ValueError("end_length: must be below half the length")
            if threaded < 2.0 * lead:
                raise ValueError("length: too short for two thread turns")
            if self.head != "none" and self.rod_bevel in ("bottom", "both"):
                raise ValueError("rod_bevel: bottom bevel not available with a head")
            if self.drive != "none":
                if self.head == "none":
                    raise ValueError("drive: requires a head")
                if self.drive_size is None or self.drive_depth is None:
                    raise ValueError("drive_size and drive_depth: required for this drive")
                pocket = (
                    self.drive_size / math.sqrt(3.0)
                    if self.drive == "hex"
                    else self.drive_size / 2.0
                )
                face_limit = self.head_diameter / 2.0
                if self.head == "hex":
                    face_limit = (
                        0.99 * self.head_diameter / math.sqrt(3.0)
                        - self.head_diameter * (2.0 / math.sqrt(3.0) - 1.0) / 1.8
                    )
                if self.head == "pan":
                    face_limit = 0.7 * self.head_diameter / 2.0
                if self.head == "button":
                    face_limit = 0.8 * self.head_diameter / 2.0 - 0.6
                if pocket >= 0.9 * face_limit:
                    raise ValueError("drive_size: too large for this head")
                depth_limit = junction if self.head == "flat" else (self.head_height or 0.0)
                if self.drive_depth >= 0.95 * depth_limit:
                    raise ValueError("drive_depth: too deep for this head")

        if needs_nut:
            if self.nut_width is None or self.nut_thickness is None:
                raise ValueError("nut_width and nut_thickness: required for the nut")
            bore = self.d / 2.0 + 2.0 * self.nut_clearance + 0.05 * self.nut_thickness
            wall_limit = (
                self.nut_width / 2.0
                if self.nut_shape != "round"
                else self.nut_width / 2.0
            )
            if bore >= 0.92 * wall_limit:
                raise ValueError("nut_width: too small for the thread bore")
            if self.nut_thickness < self.pitch:
                raise ValueError("nut_thickness: must cover at least one pitch")

        if needs_washer:
            if self.washer_id is None or self.washer_od is None or self.washer_height is None:
                raise ValueError(
                    "washer_id, washer_od and washer_height: required for the washer"
                )
            if self.washer_od <= self.washer_id + 0.5:
                raise ValueError("washer_od: must exceed washer_id")
            chamfer = self.washer_height / 2.0 * self.washer_chamfer
            if chamfer >= 0.9 * (self.washer_od - self.washer_id) / 2.0:
                raise ValueError("washer_chamfer: too large for the washer ring")
        return self


class BearingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gear_type: Literal["Bearing"]
    rings: Literal[2, 3] = 2
    outer_diameter: float = Field(ge=10.0, le=300.0)
    bore_diameter: float = Field(ge=1.0, le=290.0)
    width: float = Field(ge=6.0, le=100.0)
    clearance: float = Field(default=0.3, ge=0.0, le=0.5)

    @model_validator(mode="after")
    def validate_bearing(self) -> Self:
        if self.bore_diameter >= self.outer_diameter:
            raise ValueError("bore_diameter: must be smaller than outer_diameter")
        if self.rings == 2:
            gap = self.bore_diameter + (self.outer_diameter - self.bore_diameter) / 2.0 - 1.0
            if self.bore_diameter >= gap - 2.5 - self.clearance:
                raise ValueError("bore_diameter: too large for the outer diameter")
        else:
            slider_inner = self.bore_diameter + (self.outer_diameter - self.bore_diameter) / 3.0
            if self.bore_diameter >= slider_inner - 2.5 - 2.0 * self.clearance:
                raise ValueError("bore_diameter: too large for the outer diameter")
        return self


class PegboardRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gear_type: Literal["Pegboard"]
    display: Literal["board", "screw", "all"] = "all"
    columns: int = Field(default=4, ge=1, le=12)
    rows: int = Field(default=4, ge=1, le=12)
    thickness: float = Field(default=8.0, ge=2.0, le=12.0)
    threaded: bool = True
    screw_style: Literal["standard", "lowprofile"] = "standard"
    resolution: int = Field(default=3, ge=1, le=4)

    @model_validator(mode="after")
    def validate_pegboard(self) -> Self:
        if self.threaded and self.thickness < 4.0:
            raise ValueError("thickness: threaded boards need at least 4 mm")
        return self


class BoxRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gear_type: Literal["Box"]
    display: Literal["box", "lid", "all"] = "all"
    box_width: float = Field(default=100.0, ge=10.0, le=300.0)
    box_depth: float = Field(default=60.0, ge=10.0, le=300.0)
    box_height: float = Field(default=40.0, ge=5.0, le=300.0)
    wall: float = Field(default=1.6, ge=0.8, le=8.0)
    bottom: float = Field(default=1.6, ge=0.8, le=8.0)
    lid_thickness: float = Field(default=1.6, ge=0.8, le=8.0)
    lip_height: float = Field(default=6.0, ge=1.0, le=30.0)
    lid_clearance: float = Field(default=0.2, ge=0.0, le=0.5)

    @model_validator(mode="after")
    def validate_box(self) -> Self:
        inner_width = self.box_width - 2.0 * self.wall
        inner_depth = self.box_depth - 2.0 * self.wall
        if min(inner_width, inner_depth) < 5.0:
            raise ValueError("wall: walls leave no interior space")
        if self.bottom >= self.box_height - 1.0:
            raise ValueError("bottom: must stay below the box height")
        lip_inner_width = inner_width - 2.0 * self.lid_clearance - 2.0 * self.wall
        lip_inner_depth = inner_depth - 2.0 * self.lid_clearance - 2.0 * self.wall
        if min(lip_inner_width, lip_inner_depth) < 3.0:
            raise ValueError("lid_clearance: lip leaves no interior space")
        return self


class GrilleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gear_type: Literal["Grille"]
    shape: Literal["rect", "round"] = "rect"
    grille_width: float = Field(default=120.0, ge=20.0, le=400.0)
    grille_depth: float = Field(default=120.0, ge=20.0, le=400.0)
    diameter: float = Field(default=120.0, ge=20.0, le=400.0)
    frame_width: float = Field(default=8.0, ge=2.0, le=40.0)
    thickness: float = Field(default=3.0, ge=1.0, le=20.0)
    pattern: Literal["slats", "hex", "circles", "solid"] = "slats"
    slat_width: float = Field(default=3.0, ge=1.2, le=30.0)
    slat_gap: float = Field(default=6.0, ge=2.0, le=60.0)
    slot_length: float = Field(default=40.0, ge=6.0, le=380.0)
    slat_direction: Literal["vertical", "horizontal"] = "vertical"
    hole_size: float = Field(default=8.0, ge=2.0, le=60.0)
    hole_spacing: float = Field(default=11.0, ge=3.0, le=80.0)
    mount_holes: Literal[0, 4] = 0
    mount_hole_d: float = Field(default=4.5, ge=1.5, le=20.0)

    @property
    def field_width(self) -> float:
        if self.shape == "round":
            return math.sqrt(2.0) * (self.diameter / 2.0 - self.frame_width)
        return self.grille_width - 2.0 * self.frame_width

    @property
    def field_depth(self) -> float:
        if self.shape == "round":
            return self.field_width
        return self.grille_depth - 2.0 * self.frame_width

    @model_validator(mode="after")
    def validate_grille(self) -> Self:
        field_width = self.field_width
        field_depth = self.field_depth
        if min(field_width, field_depth) < 6.0:
            raise ValueError("frame_width: frame leaves no opening")
        if self.pattern in ("hex", "circles"):
            if self.hole_size > self.hole_spacing - 1.2:
                raise ValueError("hole_size: must stay below hole_spacing minus 1.2 mm")
            if min(field_width, field_depth) < self.hole_spacing:
                raise ValueError("hole_spacing: too large for the opening")
        if self.pattern == "slats":
            across = self.slat_gap + self.slat_width
            along = self.slot_length + self.slat_width
            width_period = across if self.slat_direction == "vertical" else along
            depth_period = along if self.slat_direction == "vertical" else across
            if field_width < width_period or field_depth < depth_period:
                raise ValueError("slot_length: pattern does not fit the opening")
        if self.mount_holes == 4:
            if self.shape == "round":
                raise ValueError("mount_holes: only available for rectangular grilles")
            if self.mount_hole_d > self.frame_width - 2.0:
                raise ValueError("mount_hole_d: must stay below frame_width minus 2 mm")
        return self


class BevelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gear_type: Literal["Bevel"]
    modulo: float = Field(ge=0.30, le=75)
    ap: float = Field(ge=1.0, le=35)
    z: int = Field(ge=6, le=150)
    z2: int = Field(ge=6, le=150)
    wheel_hole_type: Literal["None", "Hollow", "SQR", "HEX", "CIR", "KW"] = "Hollow"
    pinion_hole_type: Literal["None", "Hollow", "SQR", "HEX", "CIR", "KW"] = "Hollow"
    wheel_SqrCR: float | None = Field(default=None, gt=0, le=999)
    wheel_HexCR: float | None = Field(default=None, gt=0, le=999)
    wheel_CirCR: float | None = Field(default=None, gt=0, le=999)
    wheel_KwF_Bore: float | None = Field(default=None, gt=0, le=999)
    wheel_KwF_Width: float | None = Field(default=None, gt=0, le=999)
    wheel_KwF_B_plus_kwD: float | None = Field(default=None, gt=0, le=999)
    pinion_SqrCR: float | None = Field(default=None, gt=0, le=999)
    pinion_HexCR: float | None = Field(default=None, gt=0, le=999)
    pinion_CirCR: float | None = Field(default=None, gt=0, le=999)
    pinion_KwF_Bore: float | None = Field(default=None, gt=0, le=999)
    pinion_KwF_Width: float | None = Field(default=None, gt=0, le=999)
    pinion_KwF_B_plus_kwD: float | None = Field(default=None, gt=0, le=999)

    @model_validator(mode="after")
    def validate_bevel_holes(self) -> Self:
        for side, teeth, mate_teeth, hole_type in (
            ("wheel", self.z, self.z2, self.wheel_hole_type),
            ("pinion", self.z2, self.z, self.pinion_hole_type),
        ):
            gamma = math.atan(teeth / mate_teeth)
            polygon_radius = (
                self.modulo * teeth - 2.5 * self.modulo * math.cos(gamma)
            ) / 3.0
            if polygon_radius <= 0:
                raise ValueError(f"{side}: radiopoligono must be greater than 0")
            radius_field = {"SQR": "SqrCR", "HEX": "HexCR", "CIR": "CirCR"}.get(hole_type)
            if radius_field:
                radius = getattr(self, f"{side}_{radius_field}")
                if radius is None:
                    raise ValueError(f"{side}_{radius_field}: required for {hole_type}")
                if radius >= polygon_radius:
                    raise ValueError(f"{side}_{radius_field}: must be smaller than radiopoligono")
            if hole_type == "KW":
                bore = getattr(self, f"{side}_KwF_Bore")
                width = getattr(self, f"{side}_KwF_Width")
                bore_plus_depth = getattr(self, f"{side}_KwF_B_plus_kwD")
                if bore is None or width is None or bore_plus_depth is None:
                    raise ValueError(f"{side}_KwF_Bore, {side}_KwF_Width and {side}_KwF_B_plus_kwD: required for KW")
                protrusion = bore_plus_depth - bore / 2
                limit = min(polygon_radius, polygon_radius * math.cos(math.pi / teeth))
                if bore / 2 >= polygon_radius or protrusion >= polygon_radius or bore <= width or math.hypot(protrusion, width) >= limit:
                    raise ValueError(f"{side}: invalid keyway geometry")
        return self
