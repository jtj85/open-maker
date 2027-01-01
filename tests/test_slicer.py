"""The slicer: what it knows, what is chosen, and beds from a design. A stand-in does what the real one would. No test starts that."""

from __future__ import annotations

import json
import sys
import time
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import numpy as np
import pytest
from conftest import Ask
from test_designs import box_of
from test_parts import box_and_lid, kept_in

from open_maker import checks
from open_maker.designs import Design
from open_maker.engine.closed import is_closed
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.parts.named import Part
from open_maker.server import Maker
from open_maker.slicer import nest, prepare, project, spools, tune
from open_maker.slicer.prepare import Job, Printing
from open_maker.slicer.profiles import Profiles, Slicer, bed_of

S1, S1_WIDE, BIG = "Maker One 0.4 nozzle", "Maker One 0.6 nozzle", "Maker Big 0.4 nozzle"
USUAL, PLA = f"0.20mm Standard @{S1}", f"Maker PLA @{S1}"


def put(folder: Path, kind: str, **profile: Any) -> None:
    file = folder / kind / f"{profile['name'].replace(' ', '_')}.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"type": kind, "instantiation": "true", **profile}), encoding="utf-8")


@pytest.fixture
def slicer(tmp_path: Path) -> Slicer:
    its = tmp_path / "slicer"
    ours = its / "system" / "Maker"
    put(ours, "machine", name="common", instantiation="false", printable_height="250", printable_area=["0x0", "250x0", "250x250", "0x250"])
    for name, nozzle in ((S1, "0.4"), (S1_WIDE, "0.6")):
        usual = {"default_print_profile": f"0.20mm Standard @{name}", "default_filament_profile": [f"Maker PLA @{name}"]}
        put(ours, "machine", name=name, inherits="common", printer_model="Maker One", printer_variant=nozzle, **usual)
        put(ours, "process", name=f"0.20mm Standard @{name}", compatible_printers=[name], layer_height="0.2")
        put(ours, "filament", name=f"Maker PLA @{name}", compatible_printers=[name], filament_type=["PLA"])
    put(ours, "machine", name=BIG, printer_model="Maker Big", printer_variant="0.4", printable_area=["0x0", "426x0", "426x420", "0x420"], printable_height="500")
    put(ours, "process", name=f"0.12mm Fine @{S1}", inherits=USUAL, layer_height="0.12")
    for name in ("PETG High Speed", "PETG", "PLA+"):
        put(ours, "filament", name=f"Maker {name} @{S1}", compatible_printers=[S1], filament_type=[name.split()[0].rstrip("+")])
    put(its / "user" / "7", "process", name="My own", inherits=USUAL, layer_height="0.3")
    (its / "AnycubicSlicerNext.conf").write_text(json.dumps({"presets": {"machine": S1}}) + "\n# MD5 checksum ABC\n", encoding="utf-8")
    return Slicer(Path(sys.executable), its)


@pytest.fixture
def printing(maker: Maker, slicer: Slicer) -> Printing:
    maker.printing = Printing(maker.settings, maker.designs, lambda: slicer)
    return maker.printing


@pytest.fixture
def box(maker: Maker, printing: Printing, monkeypatch: pytest.MonkeyPatch) -> Design:
    printing.choose({"on": True})
    monkeypatch.setattr(Job, "_slicer", stands_in)
    return kept_in(maker, box_and_lid())


def stands_in(job: Job, more: list[str], work: Path, makes: str, looks: Any = None) -> None:
    job._go_on()
    if makes == prepare.EMPTY:
        assert more[more.index("--filament-colour") + 1].count("#") == len([one for one in more if one.endswith(".stl")]) == len(job.groups)
        with zipfile.ZipFile(work / makes, "w") as archive:
            archive.writestr(project.SETTINGS, '{"filament_type": ["PLA"]}')
            archive.writestr(project.MODEL, '<model><metadata name="Application">BambuStudio-2.0.0.9</metadata></model>')
        return
    assert (work / prepare.BEDS).is_file() and job.ready  # from here on it can be opened
    (work / "plate_1.gcode").write_bytes(b"G1\n; total filament used [g] = 12.34\n; estimated printing time (normal mode) = 1h 34m 58s\n; end")
    (work / "plate_2.gcode").write_bytes(b"G1\n")  # it is still being written
    looks()
    first, *others = (one.get("seconds") for one in job.beds)
    assert first == 5698 and not any(others)
    said = "".join(f'<plate><metadata key="index" value="{at}"/><metadata key="prediction" value="{at}00"/><metadata key="weight" value="{at}.25"/></plate>' for at in (1, 2))
    prepare.shutil.copyfile(work / prepare.BEDS, work / makes)
    with zipfile.ZipFile(work / makes, "a") as archive:
        archive.writestr("Metadata/slice_info.config", f"<config>{said}</config>")


def over(printing: Printing, design: Design) -> dict[str, Any]:
    until = time.monotonic() + 20
    while printing.now({"design": design.id})["state"] == "working" and time.monotonic() < until:
        time.sleep(0.02)
    return printing.now({"design": design.id})


def test_what_it_knows(slicer: Slicer) -> None:
    profiles = Profiles(slicer.folder)
    found = [(one["model"], one["nozzle"], one["bed"]) for one in profiles.printers()]
    assert found == [("Maker Big", "0.4", [426, 420, 500]), ("Maker One", "0.4", [250, 250, 250]), ("Maker One", "0.6", [250, 250, 250])]
    there = profiles.for_printer(S1)
    assert [one["says"] for one in there["processes"]] == ["0.12mm Fine", "0.20mm Standard", "My own"]  # those that somebody saved too
    assert (there["process"], there["filament"]) == (USUAL, PLA)
    own = profiles.whole("process", "My own")
    assert own and own["layer_height"] == "0.3" and own["compatible_printers"] == [S1] and own["inherits"] == ""
    assert profiles.chosen_there() == S1 and profiles.whole("process", "nothing") is None
    (slicer.folder / "AnycubicSlicerNext.conf").write_text("?", encoding="utf-8")
    put(slicer.folder / "user" / "7", "process", name="Newer", inherits=USUAL)
    assert profiles.chosen_there() is None and "Newer" in [one["name"] for one in profiles.for_printer(S1)["processes"]]


def test_a_circle_of_profiles_ends(tmp_path: Path) -> None:
    put(tmp_path / "system" / "x", "process", name="a", inherits="b")
    put(tmp_path / "system" / "x", "process", name="b", inherits="a")
    assert Profiles(tmp_path).whole("process", "a")


@pytest.mark.parametrize("area", [None, [], ["0x0"], ["a"], ["0x0", "9"]])
def test_a_printer_without_a_size_is_none(area: Any) -> None:
    assert bed_of({"printable_area": area, "printable_height": "250"}) is None


def test_choosing_a_printer_changes_what_designs_are_measured_against(printing: Printing) -> None:
    assert printing.about() == {"here": True, "on": False} and checks.printer_mm == checks.BED_MM
    first = printing.choose({"on": True})
    assert (first["printer"], first["bed"]) == (S1, [250, 250, 250]) and checks.printer_mm == (250, 250, 250)
    assert printing.choose({"process": "My own"})["process"] == "My own"
    assert printing.choose({"printer": S1_WIDE})["process"] == f"0.20mm Standard @{S1_WIDE}"  # the other one doesn't go with it
    for wrong in ({"printer": "x"}, {"process": "My own "}, {"filament": PLA}):
        with pytest.raises(MakerError):
            printing.choose(wrong)
    gone = Printing(printing.settings, printing.designs, lambda: None)
    assert gone.about() == {"here": False, "on": False} and checks.printer_mm == (250, 250, 250)
    assert printing.choose({"on": False}) == {"here": True, "on": False} and checks.printer_mm == checks.BED_MM


def test_the_bed_is_that_of_the_printer_everywhere(ask: Ask, maker: Maker, printing: Printing) -> None:
    design = kept_in(maker, box_and_lid())
    assert "256 × 256" in ask(f"/api/designs/{design.id}/1/parts")[1]["data"]["bed"]["says"]
    assert ask("/api/slicer", {"on": True})[1]["data"]["printer"] == S1 and ask("/api/health")[1]["data"]["slicer"] is True
    assert "250 × 250 × 250" in ask(f"/api/designs/{design.id}/1/parts")[1]["data"]["bed"]["says"]
    assert "250 × 250 × 250" in json.dumps(ask("/api/check", {"design": design.id, "number": 1})[1], ensure_ascii=False)


def test_without_the_slicer(maker: Maker) -> None:
    printing = Printing(maker.settings, maker.designs, lambda: None)
    for does in (printing.choose, printing.begin, printing.colours, printing.open):
        with pytest.raises(MakerError) as said:
            does({"on": True})
        assert said.value.code == "no_slicer"


def test_from_a_design_to_beds(ask: Ask, maker: Maker, printing: Printing, box: Design, monkeypatch: pytest.MonkeyPatch) -> None:
    ask("/api/filaments/paint", {"design": box.id, "name": "Leaf", "hex": "#3f8a3a"})
    ask("/api/filaments/paint", {"design": box.id, "part": "Lid", "name": "Lemon", "hex": "#f2d43a"})
    what = {"design": box.id, "number": 1}
    assert ask("/api/print", what)[1]["data"]["state"] == "none"
    colours = ask("/api/print/colours", what)[1]["data"]["colours"]
    assert [(one["hex"], one["parts"], one["filament"]) for one in colours] == [("#3f8a3a", 1, PLA), ("#f2d43a", 1, PLA)]
    assert ask("/api/print/begin", {**what, "filaments": [PLA]})[0] == 422
    petg = f"Maker PETG @{S1}"
    assert ask("/api/print/begin", {**what, "filaments": [PLA, petg]})[0] == 200
    made = over(printing, box)
    assert (made["state"], made["trouble"], made["sliced"], made["number"]) == ("done", "", True, 1)
    assert made["beds"] == [{"number": 1, "colours": [0], "parts": ["Box"], "seconds": 100, "grams": 1.2}, {"number": 2, "colours": [1], "parts": ["Lid"], "seconds": 200, "grams": 2.2}]
    assert [one["filament"] for one in made["colours"]] == [PLA, petg]
    kept = maker.settings.folder / "prints" / box.id
    assert sorted(one.name for one in kept.iterdir()) == ["Box-with-a-lid-v1.3mf", "beds.json"]
    again = Printing(maker.settings, maker.designs, printing._seeks)  # after a new start it is still there
    assert again.now(what) == made
    opened: list[list[str]] = []
    monkeypatch.setattr(prepare.subprocess, "Popen", lambda command, **_: opened.append(command))
    assert ask("/api/print/open", what)[0] == 200 and opened == [[sys.executable, str(kept / "Box-with-a-lid-v1.3mf")]]
    (kept / "Box-with-a-lid-v1.3mf").unlink()
    assert ask("/api/print/open", what)[0] == 404


def test_one_at_a_time_and_it_can_be_stopped(maker: Maker, printing: Printing, box: Design, monkeypatch: pytest.MonkeyPatch) -> None:
    def waits(job: Job, *_: Any) -> None:
        job._stop.wait(20)
        job._go_on()

    monkeypatch.setattr(Job, "_slicer", waits)
    other = kept_in(maker, box_and_lid(), "Another")
    printing.begin({"design": box.id, "number": 1})
    with pytest.raises(MakerError, match="another design"):
        printing.begin({"design": other.id, "number": 1})
    assert printing.now({"design": other.id}) == {"state": "none", "busy": "Box with a lid"}
    printing.stop()
    assert over(printing, box)["state"] == "stopped" and not (maker.settings.folder / "prints" / box.id / "work").exists()


def test_a_slicer_that_fails_says_so(maker: Maker, printing: Printing) -> None:
    printing.choose({"on": True})
    design = kept_in(maker, box_and_lid())
    printing.begin({"design": design.id, "number": 1})  # Python stands in for it here, and knows none of this
    made = over(printing, design)
    assert (made["state"], made["file"], made["trouble"]) == ("failed", None, "The slicer couldn't do it.")


def test_every_piece_stands_on_the_bed_that_the_slicer_will_see_it_on(tmp_path: Path) -> None:
    with zipfile.ZipFile(tmp_path / "empty.3mf", "w") as archive:
        archive.writestr(project.SETTINGS, "{}")
        archive.writestr(project.MODEL, "<model/>")
    blocks = [Part(f"Block <{at}>", box_of((0, 0, 0), (100, 90, 5))) for at in range(9)]
    beds = project.write(tmp_path / "empty.3mf", tmp_path / "beds.3mf", "A & B", [blocks, blocks[:1]], (250, 250, 250))
    assert [(one["number"], one["colours"], len(one["parts"])) for one in beds] == [(1, [0], 4), (2, [0], 4), (3, [0], 1), (4, [1], 1)]
    with zipfile.ZipFile(tmp_path / "beds.3mf") as archive:
        model, things = ElementTree.fromstring(archive.read(project.MODEL)), ElementTree.fromstring(archive.read(project.THINGS))
    core = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
    places = {str(one.get("objectid")): [float(side) for side in str(one.get("transform")).split()[9:]] for one in model.iter(f"{core}item")}
    for at, plate in enumerate(things.findall("plate")):
        left, front = at % 2 * 300, -(at // 2) * 300  # two beside each other, the next two before them
        for one in plate.iterfind("model_instance/metadata[@key='object_id']"):
            x, y, z = places[str(one.get("value"))]
            assert left + 5 <= x <= left + 155 and front + 5 <= y <= front + 155 and z == 0
    assert {one.get("value") for one in things.iterfind("plate/metadata[@key='plater_name']")} == {""}  # the slicer falls over a name
    assert [one.get("value") for one in things.iterfind("object/metadata[@key='extruder']")] == ["1"] * 9 + ["2"]
    with pytest.raises(MakerError, match="larger than the printer"):
        project.write(tmp_path / "empty.3mf", tmp_path / "beds.3mf", "x", [[Part("Long", box_of((0, 0, 0), (260, 5, 5)))]], (250, 250, 250))


def test_pieces_go_into_corners_and_windows_and_never_onto_each_other() -> None:
    def of(*boxes: tuple[int, int, int, int]) -> Any:
        return np.array([face for x, y, right, back in boxes for face in box_of((x, y, 0), (right, back, 5))], dtype=float)

    frame = ((0, 0, 200, 20), (0, 180, 200, 200), (0, 0, 20, 200), (180, 0, 200, 200))
    corner = ((0, 0, 120, 20), (0, 0, 20, 90))
    shapes = [frame, corner, corner, corner, corner, ((0, 0, 40, 30),), ((0, 0, 30, 60),)] + [((0, 0, 11, 7),)] * 12
    places = nest.nest([of(*one) for one in shapes], (250, 250))
    assert {one.bed for one in places} <= {0, 1}  # by the boxes around them it would be three
    lying = []
    for boxes, place in zip(shapes, places, strict=True):
        its = nest.turn(of(*boxes), place)[..., :2].reshape(len(boxes), -1, 2) + [place.x, place.y]
        assert its.min() >= nest.EDGE_MM - 0.01 and its.max() <= 250 - nest.EDGE_MM + 0.01
        lying.append((place.bed, its.min(axis=1), its.max(axis=1)))
    for at, (bed, low, high) in enumerate(lying):
        for its_bed, its_low, its_high in lying[:at]:
            gap = np.maximum(low[:, None] - its_high[None], its_low[None] - high[:, None]).max(axis=-1)
            assert bed != its_bed or gap.min() > 0.5 * nest.APART_MM  # of two corners that look at each other this is less than what is between them


def test_one_that_leaves_no_edge_free_lies_alone_in_the_middle() -> None:
    large, small = (np.array(box_of((0, 0, 0), size), dtype=float) for size in ((248, 248, 5), (10, 10, 5)))
    assert nest.nest([small, large], (250, 250)) == [nest.Put(1, 0, 120, 120), nest.Put(0, 0, 1, 1)]


FASTER = {"layer_height": "0.24", "top_shell_layers": "4"}


def test_what_the_maker_changes_for_higher_layers() -> None:
    usual = {"name": "a", "layer_height": "0.2", "top_shell_layers": "5", "inner_wall_speed": "300", "initial_layer_speed": "50"}
    others = [usual, {**usual, "name": "b", **FASTER, "initial_layer_speed": "40"}, {**usual, "layer_height": "0.28"}, {**usual, "layer_height": "0.12"}]
    assert tune.quicker(usual, others, 0.4) == FASTER
    assert tune.quicker(usual, others, 0.25) == {}  # too high for this nozzle
    assert tune.quicker(usual, [usual], 0.4) == {}


def test_each_piece_gets_what_suits_it() -> None:
    def why(*boxes: Any) -> list[str]:
        its, why = tune.settings([face for low, high in boxes for face in box_of(low, high)], FASTER)
        assert ("layer_height" in its, "enable_support" in its, "brim_type" in its) == ("quick" in why, "supports" in why, "brim" in why)
        return why

    assert why(((0, 0, 0), (80, 10, 40))) == ["quick"]
    assert why(((0, 0, 0), (20, 10, 10))) == []  # a pin stays fine
    assert why(((0, 0, 0), (10, 10, 60))) == ["quick", "brim"]
    assert why(((0, 0, 0), (20, 20, 30)), ((0, 0, 30), (80, 20, 35))) == ["quick", "supports"]
    assert "supports" not in why(((0, 0, 0), (10, 20, 30)), ((28, 0, 0), (38, 20, 30)), ((0, 0, 30), (38, 20, 35)))  # a bridge, 18 mm wide
    assert "supports" in why(((0, 0, 0), (10, 20, 30)), ((48, 0, 0), (58, 20, 30)), ((0, 0, 30), (58, 20, 35)))
    assert "supports" not in why(((1, 1, 0), (59, 19, 30)), ((0, 0, 30), (60, 20, 35)))  # a narrow edge all around
    roof = [((0, 0, 0), (60, 0, 0), (60, 30, 30)), ((0, 0, 0), (60, 30, 30), (0, 30, 30))]
    assert tune.aslant(np.array(roof, dtype=float)) == 1


def test_what_is_set_goes_to_the_piece_and_only_when_it_was_wished(printing: Printing, box: Design, maker: Maker) -> None:
    def sets() -> dict[str, str]:
        printing.begin({"design": box.id, "number": 1})
        assert over(printing, box)["state"] == "done"
        return seen[-1]

    seen: list[dict[str, str]] = []
    usual = project.write

    def watched(*given: Any) -> Any:
        seen.append(given[-1]("x", box_of((0, 0, 0), (10, 10, 60))))
        return usual(*given)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(project, "write", watched)
        assert printing.about()["auto"] is True and sets() == {**tune.INFILL, "brim_type": "outer_only", "brim_width": "4"}
        assert printing.now({"design": box.id})["tuned"]["brim"] >= 1
        assert printing.choose({"process": "My own"})["auto"] is False and sets() == {}
        assert printing.now({"design": box.id})["tuned"] is None
        assert printing.choose({"auto": True})["process"] == USUAL


def test_two_spools_of_one_kind_keep_their_colours(tmp_path: Path) -> None:
    file = tmp_path / "empty.3mf"
    with zipfile.ZipFile(file, "w") as archive:
        archive.writestr(project.SETTINGS, '{"filament_type": ["PLA", "PLA"], "filament_colour": ["#111111"]}')
        archive.writestr(project.MODEL, "<model/>")
    project.colour(file, ["#111111", "#222222"])
    with zipfile.ZipFile(file) as archive:
        assert json.loads(archive.read(project.SETTINGS)) == {"filament_type": ["PLA", "PLA"], "filament_colour": ["#111111", "#222222"], "filament_colour_info": ["#111111", "#222222"]}
        assert archive.read(project.MODEL) == b"<model/>"


def test_the_beds_are_never_seen_half_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    job = Job(Slicer(Path(sys.executable), tmp_path), tmp_path / "prints", Design("box", tmp_path, "Box", ""), 1, [])
    job.folder.mkdir(parents=True)
    made, copies = tmp_path / "made", prepare.shutil.copyfile
    made.write_bytes(b"whole")

    def watched(source: Path, to: Path) -> None:
        assert Path(to).suffix != ".3mf"  # the button opens what has that name
        copies(source, to)

    monkeypatch.setattr(prepare.shutil, "copyfile", watched)
    job._keep(made)
    made.write_bytes(b"sliced")
    job._keep(made)
    assert [(one.name, one.read_bytes()) for one in job.folder.iterdir()] == [(job.file, b"sliced")]


def test_in_the_window_the_beds_are_further_apart(tmp_path: Path, slicer: Slicer) -> None:
    machine = {"printer_model": "Maker One", "printable_area": ["0x0", "250x0", "250x250", "0x250"], "printable_height": "250"}
    profiles = Profiles(slicer.folder)
    assert profiles.apart(machine) == (300, 300)
    (slicer.folder / "system" / "Maker" / "Maker One_buildplate_model.stl").write_bytes(binary_stl(box_of((-132, -142, -1), (132, 134, 0))))
    assert profiles.apart(machine) == pytest.approx((314.4, 328.8))  # as the Kobra S1 has it, measured in the window
    file = tmp_path / "beds.3mf"
    with zipfile.ZipFile(tmp_path / "empty.3mf", "w") as archive:
        archive.writestr(project.MODEL, "<model/>")
        archive.writestr(project.SETTINGS, "{}")
    project.write(tmp_path / "empty.3mf", file, "x", [[Part(f"P{at}", box_of((0, 0, 0), (10, 10, 10)))] for at in range(6)], (250, 250, 250))

    def places() -> list[tuple[float, float]]:
        with zipfile.ZipFile(file) as archive:
            assert archive.testzip() is None and len(archive.namelist()) == len(set(archive.namelist()))
            return [(float(one[9]), float(one[10])) for one in (found[3].split() for found in project._ITEM.findall(archive.read(project.MODEL).decode()))]

    before = places()
    project.for_the_window(file, (250, 250, 250), (314.4, 328.8))
    moved = [(round(x - a, 3), round(y - b, 3)) for (a, b), (x, y) in zip(before, places(), strict=True)]
    assert moved == [(0, 0), (14.4, 0), (28.8, 0), (0, -28.8), (14.4, -28.8), (28.8, -28.8)]


def test_the_cube_is_closed() -> None:
    assert is_closed(prepare.CUBE)


def test_the_filament_goes_by_the_material(printing: Printing) -> None:
    chosen = printing.choose({"on": True})
    found = {said: prepare._filament(said, chosen) for said in ("", "PLA", "pla+", "PETG", "Wood")}
    assert found == {"": PLA, "PLA": PLA, "pla+": f"Maker PLA+ @{S1}", "PETG": f"Maker PETG @{S1}", "Wood": PLA}


SLOTS = [{"index": at, "status": 5, "type": "PLA High Speed", "color": colour, "consumables_percent": left} for at, (colour, left) in enumerate((([117, 120, 123], 90), ([241, 240, 237], 91), ([62, 85, 171], 92), ([253, 219, 39], 0)))]


class Cloud:
    """The printers of somebody, as the maker of them answers."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.good = "session"

    def __call__(self, way: str, body: Any = None, session: str | None = None) -> Any:
        self.asked.append(way.split("?")[0].rsplit("/", 1)[1])
        if "login" in way:
            return {"token": self.good} if body["access_token"] == "eyJa.b.c" else None
        if session != self.good:
            return None
        return [{"id": 7, "model": "Maker One"}] if "getPrinters" in way else {"multi_color_box": [{"slots": [*SLOTS, {"index": 4, "status": 4}]}]}


def test_the_spools_in_the_box_are_suggested(printing: Printing, slicer: Slicer, box: Design, maker: Maker) -> None:
    cloud = Cloud()
    printing.spools = spools.Spools(cloud)
    printing.choose({"on": True})
    what = {"design": box.id, "number": 1}
    assert "box" not in printing.colours(what) and not cloud.asked  # nobody switched it on
    with pytest.raises(MakerError, match="Sign in"):
        printing.choose({"spools": True})
    assert not printing.reads_spools
    (slicer.folder / "log").mkdir()
    (slicer.folder / "log" / "debug_1.log").write_text("id_token=eyJa.b.c&x", encoding="utf-8")
    assert printing.choose({"spools": True})["spools"] is True
    maker.designs.paint(box, {"id": "", "maker": "", "line": "", "name": "Snow", "material": "PLA", "fill": "", "hexes": ["#f0f0f0"], "finish": ""})
    there = printing.colours(what)
    assert [one["spool"]["slot"] for one in there["colours"]] == [2] and [one["slot"] for one in there["box"]["lies"]] == [1, 2, 3, 4]
    assert cloud.asked.count("info") == 1  # asked a moment ago
    assert [one["name"] for one in there["box"]["lies"]] == ["Grey", "White", "Blue", "Yellow"]
    for slots, shade in ((None, "#f1f0ed"), ([3], "#3e55ab"), ([None], "#f0f0f0")):  # as it was suggested, another one, and none
        printing.begin({**what, "spools": slots})
        over(printing, box)
        assert printing._job and printing._job.groups[0]["shade"] == shade
    cloud.good = "another"  # the session ended, so it enters again
    printing.spools._seen = None
    assert printing.colours(what)["box"]["trouble"] == ""
    assert "eyJ" not in (printing.settings.folder / "settings.json").read_text("utf-8")
    assert printing.choose({"filament": PLA})["spools"] is True and printing.choose({"spools": False})["spools"] is False


def test_each_spool_goes_to_the_colour_it_is_nearest_to() -> None:
    def group(hex_: str, material: str = "PLA") -> dict[str, Any]:
        return {"hex": hex_, "material": material}

    there = spools.spools_in([{"slots": SLOTS}])
    assert there[3]["left"] is None
    found = spools.suits([group("#f2f2f2"), group("#d1d3d5"), group("#0056b8"), group("#6a3fa0"), group("#fec600"), group("#ffffff", "PETG"), group("#f0efec")], there)
    assert [one and (one["slot"], one["alike"]) for one in found] == [(2, True), (1, False), (3, True), None, (4, True), None, (2, True)]
    assert spools.spools_in(None) == spools.spools_in([{"slots": [{"status": 5, "color": ["a"]}]}]) == []
