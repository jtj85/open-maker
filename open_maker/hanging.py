"""What of a piece hangs in the air, and what of that a printer can't draw without supports."""

from __future__ import annotations

from typing import Any

import numpy as np

from .parts import rays

ON_THE_BED_MM = 0.05
BRIDGE_MM = 20.0  # so far a printer draws its threads through the air, when something holds them at both ends
REACH_MM = 2.0  # and so far without: what sticks out less comes out well enough
FLAT = 0.98  # that is a ceiling. What leans out needs something at both ends, for it goes on and on
DROP_MM = 1.0  # so far below a place one looks for what holds it
LOOSE_MM2 = 20.0  # in the air without any of that, and the piece needs supports


def loose_mm2(corners: Any, steepest: float) -> float:
    """How much hangs in the air and is no bridge. The ceiling of a hole for a pin is one, and supports in there would only be in the way of the pin."""

    low, high = rays.box_of(corners)
    lines = rays.grid(2, low, high, 200)
    if lines is None:
        return 0.0
    inside = rays.through(corners, lines)
    shape = (len(lines.v), len(lines.u))
    sides = (float(lines.u[1] - lines.u[0]), float(lines.v[1] - lines.v[0]))
    hangs = (inside.begin > low[2] + ON_THE_BED_MM) & (-inside.into[:, 2] > steepest)
    levels = np.round(inside.begin / DROP_MM * 2)
    loose = 0
    for level in np.unique(levels[hangs]):
        here = np.zeros(shape, dtype=bool)
        here.flat[inside.line[hangs & (levels == level)]] = True
        flat = np.zeros(shape, dtype=bool)
        flat.flat[inside.line[hangs & (levels == level) & (-inside.into[:, 2] > FLAT)]] = True
        below = level * DROP_MM / 2 - DROP_MM
        solid = np.zeros(shape, dtype=bool)
        solid.flat[inside.line[(inside.begin <= below) & (inside.end >= below)]] = True
        held = np.zeros(shape, dtype=bool)
        for axis in (0, 1):
            before, after = (_to_the_next(solid, axis, back) * sides[1 - axis] for back in (False, True))
            held |= (flat & (np.minimum(before, after) <= REACH_MM)) | (before + after <= BRIDGE_MM)
        loose += int((here & ~held).sum())
    return loose * lines.cell


def _to_the_next(solid: Any, axis: int, back: bool) -> Any:
    """How many cells it is from each to the nearest solid one before it, or behind it."""

    its = np.flip(solid, axis) if back else solid
    place = np.arange(its.shape[axis]).reshape((-1, 1) if axis == 0 else (1, -1))
    last = np.maximum.accumulate(np.where(its, place, -100_000), axis=axis)
    return np.flip(place - last, axis) if back else place - last
