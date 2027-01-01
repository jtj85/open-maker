"""A project for the slicer: every piece with its name, its filament and its place on one of several beds.

The slicer writes the profiles of the project itself, into an empty one. Only the pieces and their beds are put into it here: for the
slicer's own way to arrange them, a design in many parts takes it minutes, and here it is done at once.
"""

from __future__ import annotations

import io
import json
import math
import re
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any
from xml.sax.saxutils import quoteattr

import numpy as np

from ..engine.errors import MakerError
from ..engine.geometry import viewer_mesh
from ..engine.stl import Triangle
from ..parts.bed import lying
from ..parts.named import Part
from ..system import put
from ..words import understood
from .nest import nest, turn
from .profiles import BETWEEN

NAMESPACES = 'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06"'
SETTINGS, MODEL, THINGS = "Metadata/project_settings.config", "3D/3dmodel.model", "Metadata/model_settings.config"
_PLATE = re.compile(r"<plate>(.*?)</plate>", re.DOTALL)
_ON_IT = re.compile(r'key="object_id" value="(\d+)"')
_ITEM = re.compile(r'(<item [^>]*?objectid=")(\d+)("[^>]*?transform=")([^"]+)(")')
Bed = dict[str, Any]


def write(empty: Path, file: Path, title: str, colours: Sequence[Sequence[Part]], bed: Sequence[float], goes_on: Callable[[], None] = lambda: None, tunes: Callable[[str, list[Triangle]], dict[str, str]] = lambda *_: {}) -> list[Bed]:
    """``colours``: the pieces of each. ``empty``: a project with the profiles. ``tunes``: what is set for one piece alone. What lies on which bed comes back."""

    wide, deep, high = (float(side) for side in bed)
    on_beds: list[tuple[int, list[tuple[str, Any, float, float, dict[str, str]]]]] = []
    for at, parts in enumerate(colours):
        lie = [lying(part) for part in parts]
        its = [np.asarray(one, dtype=np.float64) for one in lie]
        for part, each in zip(parts, its, strict=True):
            size = np.ptp(each.reshape(-1, 3), axis=0)
            if size[2] > high or not ((size[0] <= wide and size[1] <= deep) or (size[1] <= wide and size[0] <= deep)):
                raise MakerError(422, "too_large", f"“{part.name}” is larger than the printer, which has {wide:g} × {deep:g} × {high:g} mm.")
        sets = []
        for part, one in zip(parts, lie, strict=True):
            goes_on()
            sets.append(tunes(part.name, one))
        places = nest(its, (wide, deep), goes_on)
        for number in range(1 + max(one.bed for one in places)):
            on_beds.append((at, [(part.name, turn(each, put), put.x, put.y, tuned) for part, each, put, tuned in zip(parts, its, places, sets, strict=True) if put.bed == number]))
    across = math.ceil(math.sqrt(len(on_beds)))  # as the slicer puts them beside each other
    objects, items, things, plates = [], [], [], []
    thing = 0
    for number, (colour, pieces) in enumerate(on_beds):
        left, front = number % across * wide * BETWEEN, -(number // across) * deep * BETWEEN
        inside = []
        for name, triangles, x, y, tuned in pieces:
            goes_on()
            thing += 2
            objects.append(f'<object id="{thing - 1}" type="model">{_mesh([tuple(map(tuple, face)) for face in (np.round(triangles, 5) + 0.0).tolist()])}</object><object id="{thing}" type="model"><components><component objectid="{thing - 1}"/></components></object>')
            items.append(f'<item objectid="{thing}" transform="1 0 0 0 1 0 0 0 1 {left + x:.3f} {front + y:.3f} 0" printable="1"/>')
            says = _say(name=name, extruder=colour + 1, **tuned)
            things.append(f'<object id="{thing}">{says}<part id="{thing - 1}" subtype="normal_part">{_say(name=name, matrix="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1")}</part></object>')
            inside.append(f"<model_instance>{_say(object_id=thing, instance_id=0, identify_id=thing)}</model_instance>")
        # A bed has no name: without its window the slicer falls over one
        plates.append(f"<plate>{_say(plater_id=number + 1, plater_name="", locked='false')}{''.join(inside)}</plate>")
    with zipfile.ZipFile(empty) as before:
        made_with = before.read(MODEL).decode("utf-8", "replace").partition('<metadata name="Application">')[2].partition("<")[0] or "BambuStudio-2.0.0.8"
        settings = before.read(SETTINGS)
    head = '<?xml version="1.0" encoding="UTF-8"?>\n'
    model = (
        f'{head}<model unit="millimeter" xml:lang="en-US" {NAMESPACES}><metadata name="Application">{made_with}</metadata><metadata name="BambuStudio:3mfVersion">1</metadata>'
        f"<metadata name=\"Title\">{_text(title)}</metadata><resources>{''.join(objects)}</resources><build>{''.join(items)}</build></model>"
    )
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        archive.writestr("[Content_Types].xml", _TYPES)
        archive.writestr("_rels/.rels", _RELATIONS)
        archive.writestr(MODEL, model)
        archive.writestr(SETTINGS, settings)
        archive.writestr(THINGS, f"{head}<config>{''.join(things)}{''.join(plates)}</config>")
    put(file, packed.getvalue())
    return [{"number": number, "colours": [colour], "parts": sorted(name for name, *_ in pieces)} for number, (colour, pieces) in enumerate(on_beds, 1)]


def for_the_window(file: Path, bed: Sequence[float], apart: tuple[float, float]) -> None:
    """In its window the slicer puts the beds further from each other than it does without one, and what lies on them has to follow.
    What is written anew goes behind the rest, for the file may have hundreds of megabytes of finished beds in it."""

    with zipfile.ZipFile(file, "a", zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        plates = _PLATE.findall(archive.read(THINGS).decode("utf-8"))
        across = math.ceil(math.sqrt(len(plates)))
        moves = {thing: ((at % across) * (apart[0] - bed[0] * BETWEEN), -(at // across) * (apart[1] - bed[1] * BETWEEN)) for at, plate in enumerate(plates) for thing in _ON_IT.findall(plate)}

        def moved(item: re.Match[str]) -> str:
            x, y = moves.get(item[2], (0.0, 0.0))
            place = item[4].split()
            place[9], place[10] = f"{float(place[9]) + x:.6f}", f"{float(place[10]) + y:.6f}"
            return f"{item[1]}{item[2]}{item[3]}{' '.join(place)}{item[5]}"

        model = _ITEM.sub(moved, archive.read(MODEL).decode("utf-8"))
        before = archive.getinfo(MODEL)
        archive.filelist.remove(before)
        del archive.NameToInfo[MODEL]
        archive.writestr(MODEL, model)


def colour(file: Path, shades: Sequence[str]) -> None:
    """Of the colours that it is given the slicer keeps the first only, and then it can't tell two spools of one kind apart."""

    with zipfile.ZipFile(file) as archive:
        its = {name: archive.read(name) for name in archive.namelist()}
    settings = understood(its[SETTINGS])
    settings["filament_colour"] = settings["filament_colour_info"] = list(shades)
    its[SETTINGS] = json.dumps(settings, ensure_ascii=False, indent=4).encode()
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        for name, content in its.items():
            archive.writestr(name, content)
    put(file, packed.getvalue())


def _mesh(triangles: Any) -> str:
    mesh = viewer_mesh(triangles)
    points, corners = mesh["vertices"], mesh["indices"]
    vertices = "".join(f'<vertex x="{points[one]:.5f}" y="{points[one + 1]:.5f}" z="{points[one + 2]:.5f}"/>' for one in range(0, len(points), 3))
    faces = "".join(f'<triangle v1="{corners[one]}" v2="{corners[one + 1]}" v3="{corners[one + 2]}"/>' for one in range(0, len(corners), 3))
    return f"<mesh><vertices>{vertices}</vertices><triangles>{faces}</triangles></mesh>"


def _say(**said: Any) -> str:
    return "".join(f'<metadata key="{key}" value={quoteattr(str(value))}/>' for key, value in said.items())


def _text(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/><Default Extension="gcode" ContentType="text/x.gcode"/></Types>'
)
_RELATIONS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
)
