"""The settings for each piece: good where one sees it or needs it, and quick everywhere else.

They go to the single piece and not into the profile. So the profile stays the one of the maker of the printer, and in the slicer
one sees beside each piece what was set for it, and can take it back.

Measured with the slicer on walls and a cloud of a castle, against 0.20 mm Standard of a Kobra S1: layers of 0.24 mm take 12 and 9 %
less time, and 0.28 mm 19 and 13 % less, but one sees them. An infill that is dense only near the walls takes 4 and 8 % less, and less
filament. The one called lightning saves more still, and the pieces break more easily.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .. import checks
from ..engine.stl import Triangle
from ..parts import rays
from .profiles import Profile, as_number

QUICKER = 1.2  # so many times the usual height of a layer: what the makers' own quicker profile has
MOST_OF_NOZZLE = 0.65  # a higher layer doesn't stick well to the one below it
SLOPES = 0.12  # with more than this of its surface lying aslant one sees the steps of high layers
ASLANT = (0.2, 0.985)  # how far a surface looks up or down. Below it is as good as upright, above it is as good as flat
SMALL_MM = 45.0  # a piece that is nowhere longer: pins and hinges, where every layer counts
BRIDGE_MM = 20.0  # so far a printer draws its threads through the air, when something holds them at both ends
REACH_MM = 2.0  # and so far without: what sticks out less comes out well enough
DROP_MM = 1.0  # so far below a place one looks for what holds it
LOOSE_MM2 = 20.0  # in the air without any of that, and the piece gets supports
SLENDER = 4.0  # so many times higher than its foot is wide, and a brim has to hold it
Set = dict[str, str]
INFILL: Set = {"sparse_infill_pattern": "adaptivecubic"}
NEVER = ("name", "type", "from", "inherits", "instantiation", "setting_id", "print_settings_id", "compatible_printers", "version")


def quicker(usual: Profile, others: list[Profile], nozzle: float) -> Set:
    """What the makers themselves change for somewhat higher layers. Nothing, when they have no such profile."""

    height = as_number(usual.get("layer_height"))
    fitting = [one for one in others if height < as_number(one.get("layer_height")) <= min(height * QUICKER + 0.001, nozzle * MOST_OF_NOZZLE)]
    if not fitting:
        return {}
    its = max(fitting, key=lambda one: as_number(one.get("layer_height")))
    return {name: value for name, value in its.items() if isinstance(value, str) and usual.get(name) != value and name not in NEVER and not name.startswith(("initial_layer", "support_on", "travel", "default_"))}


def settings(triangles: list[Triangle], faster: Set) -> tuple[Set, list[str]]:
    """``triangles``: the piece as it is printed. What is set for it, and why: "quick", "supports" and "brim"."""

    found: Set = {}
    why = []
    says = {row["id"]: row["status"] == "good" for row in checks.look(triangles)}
    corners = np.asarray(triangles, dtype=np.float64)
    size = np.ptp(corners.reshape(-1, 3), axis=0)
    if size.max() > SMALL_MM:
        found |= INFILL
    if faster and size.max() > SMALL_MM and aslant(corners) <= SLOPES:
        found |= faster
        why.append("quick")
    if not says["hangs"] and loose_mm2(corners) > LOOSE_MM2:
        found |= {"enable_support": "1", "support_type": "tree(auto)", "support_on_build_plate_only": "0"}
        why.append("supports")
    if not says["stands"] or size[2] > SLENDER * foot_mm(corners):
        found |= {"brim_type": "outer_only", "brim_width": "4"}
        why.append("brim")
    return found, why


def loose_mm2(corners: Any) -> float:
    """How much hangs in the air and is no bridge. The ceiling of a hole for a pin is one, and supports in there would only be in the way of the pin."""

    low, high = rays.box_of(corners)
    lines = rays.grid(2, low, high, 200)
    if lines is None:
        return 0.0
    inside = rays.through(corners, lines)
    shape = (len(lines.v), len(lines.u))
    sides = (float(lines.u[1] - lines.u[0]), float(lines.v[1] - lines.v[0]))
    hangs = (inside.begin > low[2] + checks.ON_THE_BED_MM) & (-inside.into[:, 2] > checks.STEEPEST)
    levels = np.round(inside.begin / DROP_MM * 2)
    loose = 0
    for level in np.unique(levels[hangs]):
        here = np.zeros(shape, dtype=bool)
        here.flat[inside.line[hangs & (levels == level)]] = True
        below = level * DROP_MM / 2 - DROP_MM
        solid = np.zeros(shape, dtype=bool)
        solid.flat[inside.line[(inside.begin <= below) & (inside.end >= below)]] = True
        held = np.zeros(shape, dtype=bool)
        for axis in (0, 1):
            before, after = (_to_the_next(solid, axis, back) * sides[1 - axis] for back in (False, True))
            held |= (np.minimum(before, after) <= REACH_MM) | (before + after <= BRIDGE_MM)
        loose += int((here & ~held).sum())
    return loose * lines.cell


def _to_the_next(solid: Any, axis: int, back: bool) -> Any:
    """How many cells it is from each to the nearest solid one before it, or behind it."""

    its = np.flip(solid, axis) if back else solid
    place = np.arange(its.shape[axis]).reshape((-1, 1) if axis == 0 else (1, -1))
    last = np.maximum.accumulate(np.where(its, place, -100_000), axis=axis)
    return np.flip(place - last, axis) if back else place - last


def aslant(corners: Any) -> float:
    """How much of its surface is neither upright nor flat."""

    across = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    twice = np.linalg.norm(across, axis=1)
    up = np.abs(across[:, 2]) / np.maximum(twice, 1e-12)
    return float(twice[(up > ASLANT[0]) & (up < ASLANT[1])].sum() / max(float(twice.sum()), 1e-12))


def foot_mm(corners: Any) -> float:
    """How wide that is on which it stands, at its narrower side."""

    low = corners[:, :, 2].min()
    on_the_bed = corners[(corners[:, :, 2] < low + checks.ON_THE_BED_MM).all(axis=1)]
    return float(np.ptp(on_the_bed.reshape(-1, 3), axis=0)[:2].min()) if len(on_the_bed) else 0.0
