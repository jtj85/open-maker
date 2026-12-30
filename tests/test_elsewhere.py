"""Parts that were made elsewhere: an STL or a STEP file is brought, and a design's program draws with it."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest

from open_maker.engine import elsewhere
from open_maker.engine.errors import MakerError
from open_maker.engine.native import Native

USES = """from build123d import *
PARAMS = {"apart": {"value": 30, "min": 10, "max": 60, "step": 1, "label": "Apart"}}
def build(p):
    return {"here": brought("NAME"), "there": brought("NAME").moved(Location((p["apart"], 0, 0))) - Cylinder(2, 50)}
"""
# A box of 20 × 10 × 5 mm, the way a slicer wants it: twelve triangles that look outwards
CORNERS = [(x, y, z) for x in (0, 20) for y in (0, 10) for z in (0, 5)]
SIDES = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


def _stl(at: Path) -> Path:
    triangles = [(CORNERS[a], CORNERS[b], CORNERS[c]) for q in SIDES for a, b, c in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))]
    at.write_bytes(bytes(80) + struct.pack("<I", len(triangles)) + b"".join(struct.pack("<12fH", 0, 0, 0, *(n for corner in one for n in corner), 0) for one in triangles))
    return at


@pytest.fixture
def parts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(elsewhere, "folder", tmp_path / "parts")
    return tmp_path


def test_a_brought_stl_is_a_part_of_the_design(engine: Native, parts: Path) -> None:
    name, shape = elsewhere.bring(str(_stl(parts / "box.stl")))
    assert elsewhere.NAME.match(name) and shape.size_mm == [20, 10, 5]
    drawn = engine.draw(USES.replace("NAME", name))
    assert [part.name for part in drawn.parts] == ["here", "there"]
    assert engine.rough(USES.replace("NAME", name), {"apart": 40}) is not None  # a slider moves it


def test_a_step_file_comes_as_it_is(engine: Native, parts: Path) -> None:
    step = engine.step("from build123d import *\nPARAMS = {'w': {'value': 20, 'min': 1, 'max': 50, 'step': 1, 'label': 'W'}}\ndef build(p):\n    return Box(p['w'], 10, 5)\n", None, "box")
    (parts / "box.STP").write_bytes(step)
    name, shape = elsewhere.bring(str(parts / "box.STP"))
    assert name.endswith(".step") and shape.size_mm == [20, 10, 5]
    assert engine.draw(USES.replace("NAME", name)).parts


@pytest.mark.parametrize("asked", ["0123456789abcdef.step", "../parts/x.step", "C:/Windows/win.ini"])
def test_a_program_gets_only_what_was_brought(engine: Native, parts: Path, asked: str) -> None:
    with pytest.raises(MakerError, match="no part"):
        engine.draw(USES.replace("NAME", asked))


def test_only_models_are_brought_and_only_from_a_full_path(parts: Path) -> None:
    (parts / "words.stl").write_text("not a shape")
    (parts / "notes.txt").write_text("words")
    hidden = Path.home() / ".ssh" / "box.stl"  # also when there is none: nothing says whether a file is there
    for path, says in ((parts / "notes.txt", "Only an STL"), (Path("box.stl"), "full path"), (parts / "none.step", "full path"), (hidden, "own files"), (parts / "words.stl", "No shape")):
        with pytest.raises(MakerError, match=says):
            elsewhere.bring(str(path))
    assert not (parts / "parts").exists()  # nothing was kept


def test_a_design_takes_its_parts_along(engine: Native, parts: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name, _ = elsewhere.bring(str(_stl(parts / "box.stl")))
    version = parts / "designs" / "tray" / "1"
    version.mkdir(parents=True)
    elsewhere.keep(USES.replace("NAME", name), version)
    monkeypatch.setattr(elsewhere, "folder", parts / "another computer")
    monkeypatch.setattr(elsewhere, "designs", lambda: [version.parent])
    assert engine.draw(USES.replace("NAME", name)).parts  # found in the design, and it is what its name says
    (parts / "another computer" / name).unlink()
    (version / name).write_bytes(b"something else under its name")
    with pytest.raises(MakerError, match="no part"):
        engine.draw(USES.replace("NAME", name))


def test_an_stl_that_is_only_moved_comes_as_it_is_however_fine(engine: Native, parts: Path) -> None:
    ball = engine.draw("from build123d import *\nPARAMS = {'r': {'value': 6, 'min': 1, 'max': 50, 'step': 1, 'label': 'R'}}\ndef build(p):\n    return Sphere(p['r'])\n")
    (parts / "ball.stl").write_bytes(ball.stl)
    name, shape = elsewhere.bring(str(parts / "ball.stl"))
    assert shape.count > 5000
    moved = "    return [Pos(p['apart'], 0, 0) * Rot(90, 0, 0) * brought('NAME'), brought('NAME').rotate(Axis.Z, 45).translate((0, 40, 0))]\n"
    drawn = engine.draw(USES.rpartition("    return")[0] + moved.replace("NAME", name))
    assert len(drawn.triangles) == 2 * shape.count  # every triangle, twice, and none of them made anew
    assert engine.step(USES.rpartition("    return")[0] + moved.replace("NAME", name), None, "balls").startswith(b"ISO-10303-21;")  # as solids when they are asked for


def test_a_design_may_have_many_parts(engine: Native) -> None:
    many = "from build123d import *\nPARAMS = {'n': {'value': 30, 'min': 1, 'max': 200, 'step': 1, 'label': 'N'}}\ndef build(p):\n    return {f'block {i}': Pos(i * 12, 0, 0) * Box(10, 10, 10) for i in range(int(p['n']))}\n"
    assert len(engine.draw(many).parts) == 30
    assert len(engine.draw(many, {"n": 120}).parts) == 120


def test_with_many_parts_a_check_says_only_what_is_not_good() -> None:
    from open_maker.turn import MOST_CHECKED, checked

    few = [{"id": "fits-1", "label": "Lid: fits", "status": "good", "says": "It fits."}, {"id": "air-1", "label": "Lid: air", "status": "look", "says": "0.1 mm of air."}]
    assert json.loads(checked(few)) == few
    many = [{**few[0], "id": f"fits-{at}", "says": "It fits the printer. " * 20} for at in range(60)] + [few[1]]
    said = checked(many)
    assert len(said) < MOST_CHECKED and json.loads(said.partition("\n")[0]) == [few[1]] and "other 60 checks are good" in said
