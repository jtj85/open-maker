"""The printers, processes and filaments that the slicer knows: those it came with, and those somebody saved in it."""

from __future__ import annotations

import contextlib
import json
import os
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

from ..engine.errors import MakerError
from ..engine.stl import read_stl_bytes
from ..words import understood

Profile = dict[str, Any]
KINDS = ("machine", "process", "filament")
BETWEEN = 1.2  # a bed begins where the one before it did, and this many times its width further. The slicer knows by the place which bed is meant
DEEPEST = 12  # so many profiles may stand on each other. More is a circle


class Slicer(NamedTuple):
    """Where it lies. Two of them are the same when both paths are."""

    program: Path
    folder: Path


def find() -> Slicer | None:
    if sys.platform != "win32":
        return None
    program = Path(os.environ.get("PROGRAMFILES") or r"C:\Program Files") / "AnycubicSlicerNext" / "AnycubicSlicerNext.exe"
    folder = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "AnycubicSlicerNext"
    return Slicer(program, folder) if program.is_file() and (folder / "system").is_dir() else None


class Profiles:
    """Read when they are asked for, and again when a file came or went."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._lock = threading.Lock()
        self._seen: Any = None
        self._kept: dict[str, dict[str, Profile]] = {}

    def apart(self, printer: Profile) -> tuple[float, float]:
        """How far one bed is from the next in the window of the slicer. It goes by its drawing of the bed, which may be wider than what can be
        printed on: 1 mm less on each side, and a fifth more."""

        wide, deep, _ = bed_of(printer) or (0.0, 0.0, 0.0)
        for file in (self.folder / "system").glob(f"*/{printer.get('printer_model')}_buildplate_model.stl"):
            with contextlib.suppress(OSError, ValueError, MakerError):
                corners = np.asarray(read_stl_bytes(file.read_bytes())[1], dtype=np.float64).reshape(-1, 3)
                size = np.ptp(corners, axis=0)
                wide, deep = max(wide, round(float(size[0]), 2) - 2), max(deep, round(float(size[1]), 2) - 2)
                break
        return wide * BETWEEN, deep * BETWEEN

    def _files(self) -> Iterator[tuple[str, Path]]:
        for above in ("system", "user"):  # somebody's own come later, so they count when the name is the same
            for owner in sorted(path for path in (self.folder / above).glob("*") if path.is_dir()):
                for kind in KINDS:
                    yield from ((kind, file) for file in sorted((owner / kind).rglob("*.json")))

    def _all(self) -> dict[str, dict[str, Profile]]:
        with self._lock:
            files = list(self._files())
            seen = [(str(file), file.stat().st_mtime_ns) for _, file in files if file.is_file()]
            if seen != self._seen:
                kept: dict[str, dict[str, Profile]] = {kind: {} for kind in KINDS}
                for kind, file in files:
                    read = _read(file)
                    if read and isinstance(read.get("name"), str) and read.get("type", kind) == kind:
                        kept[kind][read["name"]] = read
                self._kept, self._seen = kept, seen
            return self._kept

    def whole(self, kind: str, name: str) -> Profile | None:
        """A profile with everything that it takes from the ones it stands on. The slicer's own command doesn't look those up."""

        return _whole(self._all()[kind], kind, name)

    def _usable(self, kind: str) -> Iterator[Profile]:
        known = self._all()[kind]
        for name, one in known.items():
            if one.get("instantiation", "true") == "true" and (whole := _whole(known, kind, name)):
                yield whole

    def printers(self) -> list[dict[str, Any]]:
        """Each printer with each of its nozzles."""

        found = []
        for one in self._usable("machine"):
            if size := bed_of(one):
                found.append({"name": one["name"], "model": str(one.get("printer_model") or one["name"]), "nozzle": str(one.get("printer_variant") or ""), "bed": size})
        return sorted(found, key=lambda one: (one["model"], one["nozzle"]))

    def for_printer(self, printer: str) -> dict[str, Any]:
        """What goes with this one, and what the slicer itself would take."""

        machine = self.whole("machine", printer) or {}
        processes = [{"name": one["name"], "says": _short(one["name"])} for one in self._usable("process") if _goes_with(one, printer)]
        filaments = [{"name": one["name"], "says": _short(one["name"]), "material": _first(one.get("filament_type"))} for one in self._usable("filament") if _goes_with(one, printer)]
        processes.sort(key=lambda one: one["says"])
        filaments.sort(key=lambda one: one["says"])
        return {
            "processes": processes,
            "filaments": filaments,
            "process": _usual([machine.get("default_print_profile")], processes),
            "filament": _usual(_listed(machine.get("default_filament_profile")), filaments),
        }

    def chosen_there(self) -> str | None:
        """The printer that is chosen in the slicer now."""

        try:
            text = (self.folder / "AnycubicSlicerNext.conf").read_text(encoding="utf-8-sig")
            kept, _ = json.JSONDecoder().raw_decode(text)  # behind it stands a checksum
            name = kept["presets"]["machine"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return name if isinstance(name, str) else None


def _whole(known: dict[str, Profile], kind: str, name: str) -> Profile | None:
    chain: list[Profile] = []
    above: Any = name
    while isinstance(above, str) and above in known and len(chain) < DEEPEST:
        chain.append(known[above])
        above = known[above].get("inherits")
    if not chain:
        return None
    whole: Profile = {}
    for one in reversed(chain):
        whole |= one
    return {**whole, "name": name, "type": kind, "from": "system", "inherits": "", "instantiation": "true"}


def _read(file: Path) -> Profile | None:
    try:
        read = understood(file.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return read if isinstance(read, dict) else None


def _listed(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [value]


def _first(value: Any) -> str:
    return str(_listed(value)[0]) if value else ""


def _goes_with(one: Profile, printer: str) -> bool:
    return not one.get("compatible_printers") or printer in _listed(one["compatible_printers"])


def _usual(wanted: list[Any], there: list[dict[str, Any]]) -> str | None:
    names = [one["name"] for one in there]
    return next((name for name in wanted if name in names), names[0] if names else None)


def _short(name: str) -> str:
    """ "0.20mm Standard @Anycubic Kobra S1 0.4 nozzle": the printer was chosen already. What stands behind it stays."""

    before, at, behind = name.partition(" @")
    more = behind.partition(" - ")[2] if at else ""
    return f"{before} - {more}" if more else before


def bed_of(machine: Profile) -> list[float] | None:
    """How wide, deep and high it prints, in mm."""

    try:
        corners = [[float(side) for side in str(corner).split("x")] for corner in _listed(machine.get("printable_area"))]
        size = [max(one) - min(one) for one in zip(*corners, strict=True)] + [float(_first(machine.get("printable_height")))]
    except ValueError:
        return None
    return size if len(size) == 3 and all(side > 0 for side in size) else None


def as_number(value: Any) -> float:
    try:
        return float(_first(value))
    except ValueError:
        return 0.0
