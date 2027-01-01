"""From a design to beds that are ready to print: each colour on beds of its own, with the profiles that were chosen in the slicer.

First the project is made, and from then on it can be opened. Then the slicer slices it without its window, and for each bed one
learns how long it takes and how much it weighs. One at a time: a slicer needs the whole computer.
"""

from __future__ import annotations

import atexit
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any
from xml.etree import ElementTree  # only for what our own slicer wrote just now

from .. import checks, hosted
from ..designs import Design, Designs, Version, as_json
from ..engine.errors import MakerError
from ..engine.geometry import binary_stl
from ..engine.stl import Triangle
from ..files import file_name
from ..parts.named import Part, of
from ..settings import Settings
from ..system import put, words_in
from ..words import understood
from . import project, tune
from .profiles import Profile, Profiles, Slicer, as_number, bed_of, find
from .project import Bed
from .spools import Spools, suits

GREY = "#c8c8c8"
_CORNERS = [(x, y, z) for z in (0.0, 5.0) for y in (0.0, 5.0) for x in (0.0, 5.0)]
CUBE = [(_CORNERS[a], _CORNERS[b], _CORNERS[c]) for a, b, c in ((0, 2, 1), (1, 2, 3), (4, 5, 6), (5, 7, 6), (0, 1, 4), (1, 5, 4), (2, 6, 3), (3, 6, 7), (0, 4, 2), (2, 4, 6), (1, 3, 5), (3, 7, 5))]
LOOK_SECONDS = 1.0
EMPTY, BEDS, SLICED = "empty.3mf", "beds.3mf", "sliced.3mf"
_BED_FILE = re.compile(r"plate_(\d+)\.gcode\Z")
_TIME = re.compile(rb"; estimated printing time \(normal mode\) = ([^\r\n]+)")
_GRAMS = re.compile(rb"; total filament used \[g\] = ([0-9.]+)")
_ERROR = re.compile(r"\[error\]\s*(.+)")
_HARMLESS = "calc_exclude_triangles"


class Stopped(Exception):  # noqa: N818  # nothing went wrong
    pass


class Printing:
    """``seeks`` says where the slicer is. A test has one of its own."""

    def __init__(self, settings: Settings, designs: Designs, seeks: Callable[[], Slicer | None] = find) -> None:
        self.settings, self.designs, self._seeks = settings, designs, seeks
        self._profiles: Profiles | None = None
        self.spools = Spools()
        self._lock = threading.Lock()
        self._job: Job | None = None
        self.bed()
        atexit.register(self.close)

    # What is chosen

    def _slicer(self) -> Slicer | None:
        slicer = None if hosted.on() else self._seeks()
        if slicer and (self._profiles is None or self._profiles.folder != slicer.folder):
            self._profiles = Profiles(slicer.folder)
        return slicer

    def _kept(self) -> dict[str, Any]:
        kept = self.settings.get("slicer")
        return kept if isinstance(kept, dict) else {}

    @property
    def on(self) -> bool:
        return self._kept().get("on") is True and not hosted.on()

    @property
    def reads_spools(self) -> bool:
        return self.on and self._kept().get("spools") is True

    def bed(self) -> None:
        """What is drawn is measured against the printer that is chosen."""

        bed = self._kept().get("bed") if self.on else None
        fits = isinstance(bed, list) and len(bed) == 3 and all(type(side) in (int, float) and side > 0 for side in bed)
        checks.printer_mm = (float(bed[0]), float(bed[1]), float(bed[2])) if fits and bed else checks.BED_MM

    def about(self) -> dict[str, Any]:
        """For the settings: whether the slicer is here, what there is to choose, and what is chosen."""

        slicer = self._slicer()
        if not slicer or not self._profiles:
            return {"here": False, "on": False}
        if not self.on:
            return {"here": True, "on": False}
        return {"here": True, "on": True, "printers": self._profiles.printers(), **self._chosen(self._profiles)}

    def _chosen(self, profiles: Profiles) -> dict[str, Any]:
        kept = self._kept()
        there = profiles.for_printer(str(kept.get("printer")))
        usual = there["process"]
        for one, many in (("process", "processes"), ("filament", "filaments")):  # the slicer may have lost it with a new version
            if kept.get(one) in [each["name"] for each in there[many]]:
                there[one] = kept[one]
        if auto := kept.get("auto", True) is True:  # what the maker of the printer takes, and for each piece what suits it
            there["process"] = usual
        return {"printer": kept.get("printer"), "bed": kept.get("bed"), "auto": auto, "spools": self.reads_spools, **there}

    def choose(self, given: dict[str, Any]) -> dict[str, Any]:
        if not self._slicer() or not self._profiles:
            raise MakerError(404, "no_slicer", "Anycubic Slicer Next isn't on this computer. Install it, open it once, and try it again.")
        if given.get("on") is False:
            self.settings.change("slicer", lambda kept: {**(kept if isinstance(kept, dict) else {}), "on": False})
            self.bed()
            return self.about()
        kept, printers = self._kept(), {one["name"]: one for one in self._profiles.printers()}
        if not printers:
            raise MakerError(404, "no_printers", "The slicer knows no printer yet. Open it once, choose yours, and try it again.")
        asked = given.get("printer")
        if asked is not None and asked not in printers:
            raise MakerError(422, "no_such_printer", "The slicer doesn't know this printer.")
        printer: str = next(str(one) for one in (asked, kept.get("printer"), self._profiles.chosen_there(), next(iter(printers))) if one in printers)
        there = self._profiles.for_printer(printer)
        auto = given["auto"] is True if "auto" in given else given.get("process") is None and kept.get("auto", True) is True
        spools = given["spools"] is True if "spools" in given else kept.get("spools") is True
        if given.get("spools") is True:  # so somebody learns at once when it can't be read
            self.spools.forget()
            self.spools.there(self._profiles.folder, printer)
        chosen = {"on": True, "printer": printer, "bed": printers[printer]["bed"], "auto": auto, "spools": spools}
        for one, many in (("process", "processes"), ("filament", "filaments")):
            names = [each["name"] for each in there[many]]
            if given.get(one) is not None and given[one] not in names:
                raise MakerError(422, "no_such_profile", "This profile doesn't go with the printer.")
            chosen[one] = next((name for name in (given.get(one), kept.get(one)) if name in names), there[one])
        self.settings.set(slicer=chosen)
        self.bed()
        return self.about()

    # One design

    def _groups(self, design: Design, version: Version) -> tuple[list[dict[str, Any]], list[list[Part]]]:
        """The colours that it is printed in, and the parts of each."""

        triangles = self.designs.triangles(design, version)
        parts: Sequence[Part] = of(version.posed, triangles) if version.parts else ()
        parts = parts or (Part(design.title, triangles),)
        groups: list[dict[str, Any]] = []
        pieces: list[list[Part]] = []
        for part in parts:
            one = design.dressed.get(part.name, design.filament)
            hex_, material, name = (one["hexes"][0], one["material"], one["name"]) if one else (GREY, "", "")
            at = next((at for at, group in enumerate(groups) if (group["hex"], group["material"]) == (hex_, material)), len(groups))
            if at == len(groups):
                groups.append({"hex": hex_, "material": material, "name": name, "parts": 0})
                pieces.append([])
            groups[at]["parts"] += 1
            pieces[at].append(part)
        return groups, pieces

    def colours(self, given: dict[str, Any]) -> dict[str, Any]:
        """Before anything is done: which colours there are, and which filament each would be printed with."""

        _, profiles = self._ready()
        design = self.designs.open(given.get("design"))
        groups, _ = self._groups(design, self.designs.version(design, given.get("number")))
        chosen = self._chosen(profiles)
        if not self.reads_spools:
            return {"colours": [{**group, "filament": _filament(group["material"], chosen)} for group in groups], **chosen}
        box: dict[str, Any] = {"lies": [], "trouble": ""}
        try:
            box["lies"] = [{**one, "filament": _filament(one["material"], chosen)} for one in self.spools.there(profiles.folder, str(chosen["printer"]))]
        except MakerError as exc:  # one can print without knowing it
            box["trouble"] = str(exc)
        found = suits(groups, box["lies"])
        return {"colours": [{**group, "spool": spool, "filament": _filament(spool["material"] if spool else group["material"], chosen)} for group, spool in zip(groups, found, strict=True)], "box": box, **chosen}

    def _ready(self) -> tuple[Slicer, Profiles]:
        slicer = self._slicer()
        if not slicer or not self._profiles or not self.on:
            raise MakerError(409, "no_slicer", "The slicer isn't connected. Connect it in the settings, under “My workshop”.")
        return slicer, self._profiles

    def begin(self, given: dict[str, Any]) -> dict[str, Any]:
        slicer, profiles = self._ready()
        design = self.designs.open(given.get("design"))
        version = self.designs.version(design, given.get("number"))
        groups, pieces = self._groups(design, version)
        chosen = self._chosen(profiles)
        wanted = given.get("filaments") or [_filament(group["material"], chosen) for group in groups]
        names = [one["name"] for one in chosen["filaments"]]
        if not isinstance(wanted, list) or len(wanted) != len(groups) or any(one not in names for one in wanted):
            raise MakerError(422, "no_such_profile", "Choose a filament for each colour.")
        machine, process = profiles.whole("machine", str(chosen["printer"])), profiles.whole("process", str(chosen["process"]))
        filaments = [profiles.whole("filament", str(name)) for name in wanted]
        others = [one for each in chosen["processes"] if (one := profiles.whole("process", each["name"])) and _family(each["name"]) == _family(str(chosen["process"]))]
        if not machine or not process or None in filaments:
            raise MakerError(409, "no_such_profile", "The slicer doesn't have one of these profiles any more. Choose it again in the settings.")
        for group, name in zip(groups, wanted, strict=True):
            group["filament"] = name
        if self.reads_spools:  # in the slicer they have the colour of their spool, so it finds the right place in the box by itself
            lies = {one["slot"]: one for one in self.spools.last()}
            slots = given.get("spools")
            if not isinstance(slots, list) or len(slots) != len(groups):
                slots = [one and one["slot"] for one in suits(groups, self.spools.last())]
            for group, slot in zip(groups, slots, strict=True):
                group["shade"] = lies[slot]["hex"] if type(slot) is int and slot in lies else group["hex"]
        with self._lock:
            if self._job and self._job.state == "working":
                raise MakerError(409, "busy", "The slicer is still preparing another design. Wait for it, or stop it.")
            self._job = job = Job(slicer, self.settings.folder / "prints", design, version.number, groups)
            job.bed, job.apart = bed_of(machine) or checks.printer_mm, profiles.apart(machine)
            job.faster = tune.quicker(process, others, as_number(machine.get("nozzle_diameter"))) if chosen["auto"] else None
        threading.Thread(target=job.run, args=(pieces, machine, process, [one for one in filaments if one]), name="maker-print", daemon=True).start()
        return job.about()

    def now(self, given: dict[str, Any]) -> dict[str, Any]:
        """The beds of this design: of the work that goes on, or of the last time."""

        job = self._job
        design = self.designs.open(given.get("design"))
        if job and job.design == design.id:
            return job.about()
        busy = {"busy": job.title} if job and job.state == "working" else {}
        try:
            last = understood(words_in(self.settings.folder / "prints" / design.id / "beds.json"))
        except (OSError, ValueError):
            return {"state": "none", **busy}
        return {**last, **busy} if isinstance(last, dict) else {"state": "none", **busy}

    def stop(self) -> None:
        if self._job:
            self._job.stop()

    close = stop

    def open(self, given: dict[str, Any]) -> None:
        """In the window of the slicer. What happens there is up to the person, and so is the print."""

        slicer, _ = self._ready()
        design = self.designs.open(given.get("design"))
        name = self.now(given).get("file")
        file = self.settings.folder / "prints" / design.id / str(name)
        if not isinstance(name, str) or Path(name).name != name or not file.is_file():
            raise MakerError(404, "no_beds", "Prepare the print first.")
        try:
            subprocess.Popen([str(slicer.program), str(file)], cwd=slicer.program.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            raise MakerError(500, "no_slicer", "The slicer could not be started.") from exc


def _family(name: str) -> str:
    """ "0.20mm Standard @…" and "0.24mm Standard @…" belong together, "0.20mm High Quality" does not."""

    return name.partition("mm ")[2]


def _filament(material: str, chosen: dict[str, Any]) -> str | None:
    """The chosen one, unless the design says another material: then one of that."""

    there = chosen["filaments"]
    usual = next((one for one in there if one["name"] == chosen["filament"]), None)
    if not material or (usual and usual["material"].upper() == material.upper()):
        return chosen["filament"]
    plain = [one for one in there if one["says"].upper().endswith(f" {material.upper()}")]  # "Anycubic PLA+", and "Anycubic PETG" before "Anycubic PETG High Speed"
    same = [one for one in there if one["material"].upper() == material.upper()]
    return (plain or same or [{"name": chosen["filament"]}])[0]["name"]


class Job:
    """The work on one design. ``about`` may be asked for at any time."""

    def __init__(self, slicer: Slicer, above: Path, design: Design, number: int, groups: list[dict[str, Any]]) -> None:
        self.slicer, self.design, self.title, self.number, self.groups = slicer, design.id, design.title, number, groups
        self.bed: Sequence[float] = checks.printer_mm
        self.apart: tuple[float, float] | None = None
        self.folder, self.data = above / design.id, above.parent / "slicer"
        self.file = file_name(design.title, number, "3mf")
        self.state, self.step, self.trouble = "working", "beds", ""
        self.beds: list[Bed] = []
        self.ready = False  # it can be opened already
        self.faster: tune.Set | None = None  # set when each piece gets what suits it
        self.tuned = {"quick": 0, "supports": 0, "brim": 0}
        self._begun, self._took = time.monotonic(), 0
        self._stop = threading.Event()
        self._process: subprocess.Popen[bytes] | None = None

    def about(self) -> dict[str, Any]:
        took = self._took or round(time.monotonic() - self._begun)
        return {
            "state": self.state, "step": self.step, "trouble": self.trouble, "number": self.number, "colours": self.groups, "beds": [dict(one) for one in self.beds],
            "file": self.file if self.ready else None, "tuned": self.tuned if self.faster is not None else None, "took": took, "sliced": bool(self.beds) and all("seconds" in one for one in self.beds),
        }  # fmt: skip

    def stop(self) -> None:
        self._stop.set()
        if self._process and self._process.poll() is None:
            with contextlib.suppress(OSError):
                self._process.kill()

    def run(self, pieces: list[list[Part]], machine: Profile, process: Profile, filaments: Sequence[Profile]) -> None:
        work, state = self.folder / "work", "done"
        try:
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True, exist_ok=True)
            self._lay(work, pieces, machine, process, filaments)
            self._slice(work)
        except Stopped:
            state = "stopped"
        except MakerError as exc:
            state, self.trouble = "failed", str(exc)
        except Exception as exc:  # what went wrong stays on this computer, in the Terminal  # noqa: BLE001
            print(f"[open-maker] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
            state, self.trouble = "failed", "The print could not be prepared. Try it again."
        finally:
            self._took = max(1, round(time.monotonic() - self._begun))
            shutil.rmtree(work, ignore_errors=True)
            if self.ready:  # kept before anybody hears that it is over
                with contextlib.suppress(OSError):
                    put(self.folder / "beds.json", as_json({**self.about(), "state": state}).encode("utf-8"), 0o600)
            self.state = state

    def _lay(self, work: Path, pieces: list[list[Part]], machine: Profile, process: Profile, filaments: Sequence[Profile]) -> None:
        """The slicer takes a cube of each filament, only to write down the profiles. Then the pieces take the place of the cubes."""

        for name, one in (("machine", machine), ("process", process), *((f"filament-{at}", one) for at, one in enumerate(filaments, 1))):
            put(work / f"{name}.json", json.dumps(one, ensure_ascii=False).encode())
        cubes = [f"cube-{at}.stl" for at in range(1, len(filaments) + 1)]
        for cube in cubes:
            put(work / cube, binary_stl(CUBE))
        command = [
            "--load-settings", "machine.json;process.json",
            "--load-filaments", ";".join(f"filament-{at}.json" for at in range(1, len(filaments) + 1)),
            "--load-filament-ids", ",".join(str(at) for at in range(1, len(filaments) + 1)),
            "--filament-colour", ";".join(group.get("shade", group["hex"]) for group in self.groups),
            "--arrange", "1", "--export-3mf", EMPTY, "--outputdir", str(work),
        ]  # fmt: skip
        self._slicer([*command, *cubes], work, EMPTY)
        project.colour(work / EMPTY, [group.get("shade", group["hex"]) for group in self.groups])
        self.beds = project.write(work / EMPTY, work / BEDS, self.title, pieces, self.bed, self._go_on, self._tune)
        self._keep(work / BEDS)

    def _tune(self, _name: str, triangles: list[Triangle]) -> tune.Set:
        if self.faster is None:
            return {}
        its, why = tune.settings(triangles, self.faster)
        for one in why:
            self.tuned[one] += 1
        return its

    def _slice(self, work: Path) -> None:
        self.step = "times"
        self._slicer(["--slice", "0", "--export-3mf", SLICED, "--outputdir", str(work), BEDS], work, SLICED, lambda: self._look(work))
        for number, said in sliced_in(work / SLICED).items():
            for bed in self.beds:
                if bed["number"] == number:
                    bed.update(said)
        self._keep(work / SLICED)

    def _look(self, work: Path) -> None:
        """A bed is through when the file of the next one is there, or when it says at its end what it takes."""

        for file in work.glob("plate_*.gcode"):
            found = _BED_FILE.match(file.name)
            bed = next((one for one in self.beds if found and one["number"] == int(found[1])), None)
            if bed is not None and "seconds" not in bed and (said := _said_by(file)):
                bed.update(said)

    def _keep(self, made: Path) -> None:
        """In the place of the one from before. When the slicer has that one open, this one gets a name of its own.
        It has its name only when it is whole: somebody may press the button to open it at any moment."""

        beside = self.folder / "whole.part"
        shutil.copyfile(made, beside)
        if self.apart:
            project.for_the_window(beside, self.bed, self.apart)
        for at in range(1, 100):
            file = self.folder / (self.file if at == 1 else self.file.removesuffix(".3mf") + f"-{at}.3mf")
            try:
                os.replace(beside, file)
            except OSError:
                if at == 99 or not file.exists():
                    beside.unlink(missing_ok=True)
                    raise
                continue
            self.file, self.ready = file.name, True
            break
        for old in self.folder.glob("*.3mf"):
            if old.name != self.file:
                with contextlib.suppress(OSError):
                    old.unlink()

    def _go_on(self) -> None:
        if self._stop.is_set():
            raise Stopped

    def _slicer(self, more: list[str], work: Path, makes: str, looks: Callable[[], None] = lambda: None) -> None:
        """Without its window, behind everything else that the computer does, and with data of its own."""

        self._go_on()
        self.data.mkdir(parents=True, exist_ok=True)
        says = work / "says.txt"
        flags = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS if sys.platform == "win32" else 0
        with says.open("wb") as out:
            try:
                self._process = subprocess.Popen([str(self.slicer.program), "--datadir", str(self.data), *more], cwd=work, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, creationflags=flags)
            except OSError as exc:
                raise MakerError(500, "no_slicer", "The slicer could not be started.") from exc
            if self._stop.is_set():
                self.stop()
            while True:
                try:
                    ended = self._process.wait(LOOK_SECONDS)
                    break
                except subprocess.TimeoutExpired:
                    looks()
        self._go_on()
        if ended or not (work / makes).is_file():
            found = [one.strip() for one in _ERROR.findall(says.read_text(encoding="utf-8", errors="replace")) if _HARMLESS not in one]
            raise MakerError(502, "slicer_failed", "The slicer couldn't do it" + (f": {found[-1][:300]}" if found else "."))


def _inside(file: Path, name: str) -> ElementTree.Element:
    with zipfile.ZipFile(file) as packed:
        return ElementTree.fromstring(packed.read(name))  # noqa: S314 - the slicer wrote it just now


def _values(one: ElementTree.Element) -> dict[str, str]:
    return {str(each.get("key")): str(each.get("value")) for each in one.findall("metadata")}


def sliced_in(file: Path) -> dict[int, dict[str, Any]]:
    """How long each bed takes, what it weighs, and what the slicer has to say about it."""

    found = {}
    for plate in _inside(file, "Metadata/slice_info.config").findall("plate"):
        said = _values(plate)
        if "index" in said:
            found[int(said["index"])] = {"seconds": round(float(said.get("prediction") or 0)), "grams": round(float(said.get("weight") or 0), 1)}
    return found


def _said_by(file: Path) -> dict[str, Any] | None:
    try:
        with file.open("rb") as read:
            read.seek(0, 2)
            read.seek(max(0, read.tell() - 200_000))
            end = read.read()
    except OSError:
        return None
    took, weighs = _TIME.search(end), _GRAMS.search(end)
    if not took or not weighs:
        return None
    seconds = sum(int(number) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[unit] for number, unit in re.findall(r"(\d+)([dhms])", took[1].decode("ascii", "replace")))
    return {"seconds": seconds, "grams": round(float(weighs[1]), 1)}
