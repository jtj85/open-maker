"""Pieces on as few beds as they need, by the shadows that they cast, and not by the boxes around them: small ones go into the corners of large ones, and into their windows."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from typing import Any, NamedTuple

import numpy as np

CELL_MM = 2.0
APART_MM = 5.0  # as much as parts/bed.py leaves: a brim fits in
EDGE_MM = 5.0  # of the bed, all around: for a brim, and for the line that a printer draws first

Mask = Any  # of numpy: true where the piece is, along y and then x


class Put(NamedTuple):
    bed: int
    quarters: int  # turned so many times by 90 degrees, to the left
    x: float  # where the lowest corner of the turned piece comes
    y: float


def nest(pieces: Sequence[Any], bed: tuple[float, float], goes_on: Callable[[], None] = lambda: None) -> list[Put]:
    """``pieces``: the triangles of each as an array, lying as it is printed. Each fits on a bed, somebody made sure of that."""

    flat = [np.asarray(one, dtype=np.float64)[:, :, :2] for one in pieces]
    lows = [one.reshape(-1, 2).min(axis=0) for one in flat]
    sizes = [one.reshape(-1, 2).max(axis=0) - low for one, low in zip(flat, lows, strict=True)]
    shadows = []
    for one, low in zip(flat, lows, strict=True):
        goes_on()
        shadows.append(shadow(one - low))
    cells = [int((side - 2 * EDGE_MM) / CELL_MM) for side in bed]  # across, deep
    beds: list[Any] = []  # of each the room that is taken, with the air around it
    found: list[Put | None] = [None] * len(flat)
    on_it: list[list[int]] = []
    for at in sorted(range(len(flat)), key=lambda one: (-float(sizes[one].max()), -int(shadows[one].sum()), one)):
        goes_on()
        turned = {quarter: one for quarter in range(4) if (one := np.rot90(shadows[at], -quarter)).shape[0] <= cells[1] and one.shape[1] <= cells[0]}
        if not turned:  # so large that no edge stays free: alone, in the middle of a bed
            quarter = 0 if sizes[at][0] <= bed[0] and sizes[at][1] <= bed[1] else 1
            wide, deep = sizes[at][::-1] if quarter else sizes[at]
            found[at] = Put(len(beds), quarter, (bed[0] - wide) / 2, (bed[1] - deep) / 2)
            beds.append(np.ones((cells[1], cells[0]), dtype=bool))
            on_it.append([at])
            continue
        for number in range(len(beds) + 1):
            if number == len(beds):
                beds.append(np.zeros((cells[1], cells[0]), dtype=bool))
                on_it.append([])
            place = _where(beds[number], turned)
            if place:
                quarter, row, column = place
                _take(beds[number], turned[quarter], row, column)
                found[at] = Put(number, quarter, EDGE_MM + column * CELL_MM, EDGE_MM + row * CELL_MM)
                on_it[number].append(at)
                break
    return _in_the_middle([one for one in found if one], sizes, bed, on_it)


def shadow(flat: Any) -> Mask:
    """What the piece covers of the bed, in cells. One that it only touches counts too."""

    wide, deep = (int(side / CELL_MM) + 1 for side in flat.reshape(-1, 2).max(axis=0))
    covered = np.zeros((deep, wide), dtype=bool)
    a, b, c = flat[:, 0] / CELL_MM, flat[:, 1] / CELL_MM, flat[:, 2] / CELL_MM
    twice = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    up = twice > 1e-9  # a closed piece casts the same shadow with the half of it that looks up
    a, b, c = a[up], b[up], c[up]
    low = np.floor(np.minimum(np.minimum(a, b), c)).astype(int)
    high = np.floor(np.maximum(np.maximum(a, b), c)).astype(int)
    across = high - low
    small = (across <= 1).all(axis=1)
    for x in (0, 1):
        for y in (0, 1):
            covered[np.minimum(low[small, 1] + y, high[small, 1]), np.minimum(low[small, 0] + x, high[small, 0])] = True
    for one, two, three, (left, front), (right, back) in zip(a[~small], b[~small], c[~small], low[~small], high[~small], strict=True):
        x, y = np.arange(left, right + 1) + 0.5, (np.arange(front, back + 1) + 0.5)[:, None]
        inside = np.ones((back - front + 1, right - left + 1), dtype=bool)
        for (from_x, from_y), (to_x, to_y) in ((one, two), (two, three), (three, one)):
            along, aside = to_x - from_x, to_y - from_y
            inside &= along * (y - from_y) - aside * (x - from_x) >= -(abs(along) + abs(aside)) / 2  # as far as a cell reaches
        covered[front : back + 1, left : right + 1] |= inside
    return covered


def _where(taken: Mask, turned: Mapping[int, Mask]) -> tuple[int, int, int] | None:
    """The place nearest to the front and the left corner, over all ways to turn it."""

    free = ~taken
    if not free.any():
        return None
    shape = [side * 2 for side in taken.shape]
    spectrum = np.fft.rfft2(taken, shape)
    best: tuple[float, int, int, int] | None = None
    for quarter, one in turned.items():
        meets = np.fft.irfft2(spectrum * np.conj(np.fft.rfft2(one, shape)), shape)
        rows, columns = np.nonzero(meets[: taken.shape[0] - one.shape[0] + 1, : taken.shape[1] - one.shape[1] + 1] < 0.5)
        if len(rows):
            ends = np.maximum(rows + one.shape[0], columns + one.shape[1]) * 1000.0 + rows + columns  # it grows out of the corner
            first = int(ends.argmin())
            if best is None or ends[first] < best[0]:
                best = (float(ends[first]), quarter, int(rows[first]), int(columns[first]))
    return best[1:] if best else None


_AIR = math.ceil(APART_MM / CELL_MM)
_ROUND = [(row, column) for row in range(-_AIR, _AIR + 1) for column in range(-_AIR, _AIR + 1) if math.hypot(max(abs(row) - 1, 0), max(abs(column) - 1, 0)) * CELL_MM < APART_MM]


def _take(taken: Mask, one: Mask, row: int, column: int) -> None:
    rows, columns = np.nonzero(one)
    for down, right in _ROUND:
        y, x = rows + row + down, columns + column + right
        there = (y >= 0) & (y < taken.shape[0]) & (x >= 0) & (x < taken.shape[1])
        taken[y[there], x[there]] = True


def _in_the_middle(found: list[Put], sizes: Sequence[Any], bed: tuple[float, float], on_it: list[list[int]]) -> list[Put]:
    """A bed is warmest there."""

    for those in on_it:
        ends = [(found[at].x + sizes[at][found[at].quarters % 2], found[at].y + sizes[at][1 - found[at].quarters % 2]) for at in those]
        right, back = (max(one[axis] for one in ends) for axis in (0, 1))
        left, front = min(found[at].x for at in those), min(found[at].y for at in those)
        for at in those:
            found[at] = found[at]._replace(x=found[at].x + (bed[0] - right - left) / 2, y=found[at].y + (bed[1] - back - front) / 2)
    return found


def turn(piece: Any, put: Put) -> Any:
    """The piece around the place where it comes to lie: its triangles with the lowest corner at x = 0 and y = 0."""

    each = np.asarray(piece, dtype=np.float64)
    for _ in range(put.quarters):
        each = np.stack([-each[..., 1], each[..., 0], each[..., 2]], axis=-1)
    return each - each.reshape(-1, 3).min(axis=0)
