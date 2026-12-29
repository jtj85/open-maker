"""Runs one design's program inside its box, and writes the shape.

It lies in a folder of its own because the program can read that folder. Put nothing beside it.
"""

from __future__ import annotations

import builtins
import json
import os
import platform
import sys
import time
import traceback
import types
from pathlib import Path


def _imports(name, globals=None, locals=None, fromlist=(), level=0):  # noqa: A002 - builtins hook signature
    if level == 0 and name in {"build123d", "math"}:
        return builtins.__import__(name, globals, locals, fromlist, level)
    raise ImportError("Only build123d and math may be imported.")


SAFE_BUILTINS = {
    "__import__": _imports,
    "abs": abs,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "float": float,
    "int": int,
    "len": len,
    "list": list,
    "max": max,
    "min": min,
    "range": range,
    "round": round,
    "set": set,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
    "ValueError": ValueError,
    # Pure helpers everyday CAD code reaches for; none can reach files, processes or the network.
    "all": all,
    "any": any,
    "divmod": divmod,
    "filter": filter,
    "isinstance": isinstance,
    "map": map,
    "pow": pow,
    "reversed": reversed,
    "sorted": sorted,
    "str": str,
}


# How finely a part is exported, finest first: how far a flat triangle may sit from the true curve, in millimetres, and
# the largest angle between neighbouring triangles, in radians. Printers resolve about 0.05 mm, so even the last step is
# finer than a print shows. Many small curved faces (a tyre tread) can still make hundreds of thousands of triangles,
# which take minutes to check, so a dense part gets the next step down.
EXPORT_STEPS = ((0.01, 0.1), (0.02, 0.2), (0.03, 0.35))
PLENTY_OF_TRIANGLES = 60_000
ROUGH = (0.06, 0.35)  # while somebody moves a slider: seen for a moment, and never kept
MANY_FLAT = 2000


def _mesh(part, deviation: float, angle: float) -> int:  # noqa: ANN001
    """Mesh the part anew, and return how many triangles it has.

    build123d's export_stl scales its tolerance with each edge, so it can't promise a distance.
    """

    from OCP.BRep import BRep_Tool
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRepTools import BRepTools
    from OCP.TopLoc import TopLoc_Location

    BRepTools.Clean_s(part.wrapped)  # the kernel would otherwise keep a finer mesh it already has
    BRepMesh_IncrementalMesh(part.wrapped, deviation, False, angle, True)
    from OCP.TopAbs import TopAbs_FACE  # pyright: ignore[reportAttributeAccessIssue]
    from OCP.TopExp import TopExp_Explorer  # pyright: ignore[reportAttributeAccessIssue]
    from OCP.TopoDS import TopoDS  # pyright: ignore[reportAttributeAccessIssue]

    triangles, faces = 0, TopExp_Explorer(part.wrapped, TopAbs_FACE)  # one by one in the kernel: a brought STL has a face for every triangle
    while faces.More():
        mesh = BRep_Tool.Triangulation_s(TopoDS.Face_s(faces.Current()), TopLoc_Location())
        triangles += mesh.NbTriangles() if mesh is not None else 0
        faces.Next()
    return triangles


def _export(part, path: str, rough: bool = False, plenty: int = PLENTY_OF_TRIANGLES) -> bool:  # noqa: ANN001
    """Write a binary STL in the finest step that is not too dense, or else in the coarsest.

    From the coarsest up: the finest mesh of a rippled pot takes 9 seconds, and all others together 1.
    """

    from OCP.StlAPI import StlAPI_Writer

    if _sleeps(part):
        return _as_it_came(part, path)
    if rough:
        _mesh(part, *ROUGH)
        return _written(StlAPI_Writer(), part, path)
    chosen, before = EXPORT_STEPS[-1], plenty
    for step in reversed(EXPORT_STEPS):
        triangles = _mesh(part, *step)
        if triangles > plenty:
            break
        chosen = step
        if triangles > 0.6 * plenty and triangles > 1.1 * before:
            break  # a round shape: the next step makes about twice as many, so it would only be thrown away
        if triangles == before > MANY_FLAT:
            break  # flat faces only, such as a brought STL: every step gives this very mesh, and each takes as long
        before = triangles  # a shape of flat faces has as many at every step, and gets the finest
    if step != chosen:
        _mesh(part, *chosen)
    return _written(StlAPI_Writer(), part, path)


def _written(writer, part, path: str) -> bool:  # noqa: ANN001
    writer.ASCIIMode = False
    return writer.Write(part.wrapped, path)  # fails when the file passes the sandbox's size limit


def _step(shapes: list, path: str) -> bool:
    """The exact shapes, each with its name, for other CAD programs and for workshops that mill, cut or bend."""

    from OCP.IFSelect import IFSelect_ReturnStatus
    from OCP.Interface import Interface_Static
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    writer = STEPControl_Writer()
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    for name, shape in shapes:
        Interface_Static.SetCVal_s("write.step.product.name", name)
        if writer.Transfer(shape.wrapped, STEPControl_AsIs) != IFSelect_ReturnStatus.IFSelect_RetDone:
            return False
    return writer.Write(path) == IFSelect_ReturnStatus.IFSelect_RetDone


def _named(given, name: str) -> list:  # noqa: ANN001
    """For the STEP file, whose names are plain letters: "Lamp-v2", or "Lamp-v2 Foot" and "Lamp-v2 Lower arm"."""

    if not isinstance(given, dict):
        return [(name, _woken(_solid(given)))]
    plain = ["".join(letter for letter in str(one) if letter.isascii() and (letter.isalnum() or letter in " -")).strip() or f"part {at}" for at, one in enumerate(given, 1)]
    return [(f"{name} {its}", _woken(_solid(one["shape"] if isinstance(one, dict) else one))) for its, one in zip(plain, given.values(), strict=True)]


def _solid(shape, whose: str = "build(p) must return"):  # noqa: ANN001, ANN202
    """Whatever build123d calls it: a shape with a volume. It may be several solids, one beside or inside the other."""

    from build123d import BuildPart, Compound, Part, Solid

    if isinstance(shape, BuildPart):
        shape = shape.part  # a builder context: take what it built
    if _sleeps(shape):
        return shape  # brought STLs that were only moved: Open Maker itself looks whether they are closed
    if isinstance(shape, (list, tuple)) and shape:
        shape = Compound([_solid(one, whose) for one in shape])
    if isinstance(shape, (Solid, Compound)) and not isinstance(shape, Part):
        shape = Part((shape if isinstance(shape, Compound) else Compound([shape])).wrapped)  # any 3D shape prints as a part
    if not isinstance(shape, Part) or not shape.volume > 0:
        raise ValueError(f"{whose} a solid build123d Part, got {type(shape).__name__}")
    return shape


MOST_PARTS = 100
SAID = ("lies_on", "opens", "on", "bends")  # about a part, beside its shape


def _export_parts(given: dict, output: str, rough: bool = False) -> list:
    """Several parts, each with its name, one after the other in one file. What is said about each goes back beside it.

    ``{"Box": box, "Lid": {"shape": lid, "lies_on": "top", "opens": {"up": 40}}}``. Open Maker itself looks whether that makes sense.
    """

    if not 1 <= len(given) <= MOST_PARTS:
        raise ValueError(f"A design has 1 to {MOST_PARTS} parts, not {len(given)}")
    told, triangles = [], []
    for at, (name, one) in enumerate(given.items()):
        more = one if isinstance(one, dict) else {"shape": one}
        if "shape" not in more or set(more) - {"shape", *SAID}:
            raise ValueError(f'The part "{name}" is either a shape, or {{"shape": ...}} with any of these: {", ".join(SAID)}')
        alone = f"{output}.{at}"
        if not _export(_solid(more["shape"], f'The part "{name}" must be'), alone, rough, min(PLENTY_OF_TRIANGLES, 2 * PLENTY_OF_TRIANGLES // len(given))):
            raise ValueError("build123d could not write the STL")
        corners = Path(alone).read_bytes()[84:]
        os.unlink(alone)
        triangles.append(corners)
        told.append({"name": str(name), "triangles": len(corners) // 50, **{one: _plain(more.get(one)) for one in SAID}})
    with open(output, "wb") as file:
        file.write(b"\0" * 80 + sum(one["triangles"] for one in told).to_bytes(4, "little"))
        file.writelines(triangles)
    return told


def _plain(said):  # noqa: ANN001, ANN202
    """Words and numbers, so that it can be written down. A build123d Vector is three numbers."""

    if said is None or isinstance(said, (str, int, float)):
        return said
    if isinstance(said, dict):
        return {str(name): _plain(one) for name, one in said.items()}
    try:
        return [_plain(one) for one in said]
    except TypeError:
        raise ValueError(f"What is said about a part takes words and numbers, not {type(said).__name__}") from None


# Rounding that does not fit is the most common way for a build to fail, and one edge of many is enough. So an
# edge or corner that cannot be rounded stays sharp, the others are rounded, and the result says how many were left.
ROUNDING = {"Mixin3D": {"fillet": 1, "chamfer": 2}, "Face": {"fillet_2d": 1, "chamfer_2d": 2}, "Wire": {"fillet_2d": 1, "chamfer_2d": 2}}
ROUNDING_SECONDS = 5.0  # for looking which ones fit; what has not been tried by then stays sharp


class Rounding:
    """build123d's own rounding methods, each made to do what it can. For this process only, which is thrown away."""

    def __init__(self) -> None:
        self.applied = False
        self.begin()

    def begin(self) -> None:
        """Another drawing."""

        self.left_sharp = 0
        self.until: float | None = None

    def apply(self) -> None:
        import build123d

        if self.applied:
            return
        self.applied = True
        for owner in (build123d.Part, build123d.Face, build123d.Wire):
            for base in owner.__mro__:
                for name, place in ROUNDING.get(base.__name__, {}).items():
                    if name in vars(base) and not hasattr(vars(base)[name], "strict"):
                        setattr(base, name, self._as_far_as_it_fits(vars(base)[name], place))
        build123d.RectangleRounded = self._rectangle(build123d.RectangleRounded)

    def _as_far_as_it_fits(self, strict, place: int):  # noqa: ANN001, ANN202
        """``place``: where the method takes its edges or corners, counted after ``self``."""

        def rounded(shape, *given, **named):  # noqa: ANN001, ANN002, ANN003, ANN202
            which = "edge_list" if "edge_list" in named else "vertices" if "vertices" in named else None
            corners = list(named[which] if which else given[place])

            def with_these(some):  # noqa: ANN001, ANN202
                return strict(shape, *given, **{**named, which: some}) if which else strict(shape, *given[:place], some, *given[place + 1 :], **named)

            try:
                return with_these(corners)
            except Exception:  # noqa: BLE001 - the CAD kernel has many
                if self.until is None:
                    self.until = time.monotonic() + ROUNDING_SECONDS
                kept, result = self._those_that_fit(with_these, corners, [], shape)
                self.left_sharp += len(corners) - len(kept)
                return result

        rounded.strict = strict
        return rounded

    def _those_that_fit(self, with_these, some: list, kept: list, result):  # noqa: ANN001, ANN202
        """Add as many of ``some`` as fit to those that do, halving the ones that do not."""

        if some and time.monotonic() < self.until:
            try:
                return [*kept, *some], with_these([*kept, *some])
            except Exception:  # noqa: BLE001
                if len(some) > 1:
                    for half in (some[: len(some) // 2], some[len(some) // 2 :]):
                        kept, result = self._those_that_fit(with_these, half, kept, result)
        return kept, result

    def _rectangle(self, strict):  # noqa: ANN001, ANN202
        class RectangleRounded(strict):
            """With the largest corners that fit, when those asked for do not."""

            def __init__(inner, width, height, radius, *more, **named) -> None:  # noqa: ANN001, ANN002, ANN003, N805
                super().__init__(width, height, min(radius, 0.499 * min(width, height)), *more, **named)

        return RectangleRounded


ROUNDING_HERE = Rounding()


MOST_TRIANGLES = 2_000_000  # of a brought STL, for the memory's sake. How fine one may be is decided by the time that a drawing gets
_READ: dict = {}  # what was brought, by its file: a slider draws the same program again and again


def _brought(files: dict):  # noqa: ANN202
    """``brought(name)`` for the program: a part that was made elsewhere, where it lay in its file.

    The program names it and never opens it: only the files that the request lists are read, and only as shapes.
    """

    def brought(name):  # noqa: ANN001, ANN202
        from build123d import Part
        from OCP.TopLoc import TopLoc_Location  # pyright: ignore[reportAttributeAccessIssue]

        if not isinstance(name, str) or name not in files:
            raise ValueError("brought() takes the name that `bring_part` gave, written out in the program.")
        file = files[name]
        if name.endswith(".stl"):
            return _asleep_class()(file)
        if file not in _READ:
            _READ[file] = _from_step(file)
        return Part(_READ[file].Located(TopLoc_Location()))  # its own place, so moving one leaves the next where it lay

    return brought


_ASLEEP: list = []


def _asleep_class():  # noqa: ANN202
    """A brought STL, as a Part that stays its triangles for as long as it is only moved and turned.

    Then they are written out as they came, however many they are. Whatever else is done with it makes it a solid
    first, with a flat face for every triangle, and that takes its time.
    """

    if _ASLEEP:
        return _ASLEEP[0]
    import math

    from build123d import Location, Part, Plane
    from OCP.gp import gp_Trsf, gp_Vec  # pyright: ignore[reportAttributeAccessIssue]
    from OCP.TopLoc import TopLoc_Location  # pyright: ignore[reportAttributeAccessIssue]

    class Asleep(Part):
        def __init__(self, file: str, lies=None) -> None:  # noqa: ANN001
            self.file, self.lies, self.woken = file, lies or gp_Trsf(), None
            super().__init__()

        @property
        def _wrapped(self):  # noqa: ANN202
            if self.woken is None and self.file:
                if self.file not in _READ:
                    _READ[self.file] = _from_stl(self.file)
                self.woken = _READ[self.file].Moved(TopLoc_Location(self.lies))
            return self.woken

        @_wrapped.setter
        def _wrapped(self, shape) -> None:  # noqa: ANN001
            self.woken = shape

        @property
        def asleep(self) -> bool:
            return self.woken is None

        def _after(self, first) -> "Asleep":  # noqa: ANN001, UP037
            return Asleep(self.file, first.Multiplied(self.lies))

        def moved(self, loc):  # noqa: ANN001, ANN202
            loc = loc.location if isinstance(loc, Plane) else loc
            return self._after(loc.wrapped.Transformation()) if self.asleep and isinstance(loc, Location) else super().moved(loc)

        def move(self, loc):  # noqa: ANN001, ANN202
            if not self.asleep or not isinstance(loc, Location):
                return super().move(loc)
            self.lies = loc.wrapped.Transformation().Multiplied(self.lies)
            return self

        def located(self, loc):  # noqa: ANN001, ANN202
            return Asleep(self.file, loc.wrapped.Transformation()) if self.asleep and isinstance(loc, Location) else super().located(loc)

        def locate(self, loc):  # noqa: ANN001, ANN202
            if not self.asleep or not isinstance(loc, Location):
                return super().locate(loc)
            self.lies = loc.wrapped.Transformation()
            return self

        def translate(self, vector, transform: bool = False):  # noqa: ANN001, ANN202
            if not self.asleep:
                return super().translate(vector, transform)
            by = gp_Trsf()
            by.SetTranslation(gp_Vec(*(float(one) for one in tuple(vector))))
            return self._after(by)

        def rotate(self, axis, angle: float, transform: bool = False):  # noqa: ANN001, ANN202
            if not self.asleep:
                return super().rotate(axis, angle, transform)
            by = gp_Trsf()
            by.SetRotation(axis.wrapped, math.radians(angle))
            return self._after(by)

        def __iter__(self):  # noqa: ANN204
            # `Pos(...) * part` first looks whether the part is a list of places, and would wake it for that
            if self.asleep and sys._getframe(1).f_code.co_name == "__mul__":  # noqa: SLF001
                raise TypeError("a part, and no list of places")
            return super().__iter__()

        def __deepcopy__(self, memo):  # noqa: ANN001, ANN204
            return Asleep(self.file, gp_Trsf(self.lies)) if self.asleep else super().__deepcopy__(memo)

        def __copy__(self):  # noqa: ANN204
            return Asleep(self.file, gp_Trsf(self.lies)) if self.asleep else super().__copy__()

    _ASLEEP.append(Asleep)
    return Asleep


def _sleeps(part) -> bool:  # noqa: ANN001
    """One brought STL that was only moved, or a list of nothing but such."""

    if isinstance(part, (list, tuple)):
        return bool(part) and all(_sleeps(one) and not isinstance(one, (list, tuple)) for one in part)
    return bool(_ASLEEP) and isinstance(part, _ASLEEP[0]) and part.asleep


def _woken(shape):  # noqa: ANN001, ANN202
    """As one solid part, for what needs more than its triangles."""

    from build123d import Compound, Part

    return Part(Compound([Part(one.wrapped) for one in shape]).wrapped) if isinstance(shape, (list, tuple)) else shape


def _triangles(file: str):  # noqa: ANN202
    from OCP.RWStl import RWStl  # pyright: ignore[reportAttributeAccessIssue]

    if ("mesh", file) not in _READ:
        mesh = RWStl.ReadFile_s(file)
        if mesh is None or not mesh.NbTriangles():
            raise ValueError("The STL file that was brought could not be read.")
        _READ["mesh", file] = mesh
    return _READ["mesh", file]


def _as_it_came(part, path: str) -> bool:  # noqa: ANN001
    """The triangles of a brought STL where the part lies now, with their outside outwards."""

    import struct

    every = []
    for one in part if isinstance(part, (list, tuple)) else [part]:
        mesh = _triangles(one.file)
        at = [mesh.Node(node).Transformed(one.lies) for node in range(1, mesh.NbNodes() + 1)]
        at = [(node.X(), node.Y(), node.Z()) for node in at]
        corners = [mesh.Triangle(triangle).Get() for triangle in range(1, mesh.NbTriangles() + 1)]
        corners = [(at[a - 1], at[b - 1], at[c - 1]) for a, b, c in corners if len({a, b, c}) == 3]
        six = 0.0  # six times its volume: below nothing when the triangles look inwards
        for a, b, c in corners:
            six += a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])
        if not corners or not six:
            raise ValueError("The STL file that was brought holds no solid.")
        every += corners if six > 0 else [(a, c, b) for a, b, c in corners]
    one_triangle = struct.Struct("<12fH")
    with open(path, "wb") as file:
        file.write(b"\0" * 80 + len(every).to_bytes(4, "little"))
        for a, b, c in every:
            u, v = (b[0] - a[0], b[1] - a[1], b[2] - a[2]), (c[0] - a[0], c[1] - a[1], c[2] - a[2])
            out = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            long = (out[0] ** 2 + out[1] ** 2 + out[2] ** 2) ** 0.5 or 1.0
            file.write(one_triangle.pack(out[0] / long, out[1] / long, out[2] / long, *a, *b, *c, 0))
    return True


def _from_step(file: str):  # noqa: ANN202
    from build123d import Compound, Solid
    from OCP.IFSelect import IFSelect_RetDone  # pyright: ignore[reportAttributeAccessIssue]
    from OCP.STEPControl import STEPControl_Reader  # pyright: ignore[reportAttributeAccessIssue]
    from OCP.TopAbs import TopAbs_SOLID  # pyright: ignore[reportAttributeAccessIssue]
    from OCP.TopExp import TopExp_Explorer  # pyright: ignore[reportAttributeAccessIssue]
    from OCP.TopoDS import TopoDS

    reader = STEPControl_Reader()
    if reader.ReadFile(file) != IFSelect_RetDone:
        raise ValueError("The STEP file that was brought could not be read.")
    reader.TransferRoots()
    solids, found = [], TopExp_Explorer(reader.OneShape(), TopAbs_SOLID)
    while found.More():
        solids.append(Solid(TopoDS.Solid_s(found.Current())))
        found.Next()
    if not solids:
        raise ValueError("The STEP file that was brought holds no solid.")
    return Compound(solids).wrapped


def _from_stl(file: str):  # noqa: ANN202
    """A flat face for every triangle. Neighbours share their edges from the start: sewing them together afterwards takes minutes."""

    from build123d import Compound, Solid
    from OCP.BRep import BRep_Builder  # pyright: ignore[reportAttributeAccessIssue]
    from OCP.BRepBuilderAPI import (  # pyright: ignore[reportAttributeAccessIssue]
        BRepBuilderAPI_MakeEdge,  # pyright: ignore[reportAttributeAccessIssue]
        BRepBuilderAPI_MakeFace,  # pyright: ignore[reportAttributeAccessIssue]
        BRepBuilderAPI_MakeSolid,  # pyright: ignore[reportAttributeAccessIssue]
        BRepBuilderAPI_MakeVertex,  # pyright: ignore[reportAttributeAccessIssue]
        BRepBuilderAPI_MakeWire,  # pyright: ignore[reportAttributeAccessIssue]
    )
    from OCP.TopoDS import TopoDS, TopoDS_Shell  # pyright: ignore[reportAttributeAccessIssue]

    mesh = _triangles(file)
    if mesh.NbTriangles() > MOST_TRIANGLES:
        raise ValueError(f"The STL file that was brought has {mesh.NbTriangles()} triangles, which is more than the memory holds as faces. Return it as it is, only moved or turned, or bring the part as a STEP file.")
    corners = [BRepBuilderAPI_MakeVertex(mesh.Node(one)).Vertex() for one in range(1, mesh.NbNodes() + 1)]
    edges, used, of = {}, {}, list(range(len(corners) + 1))  # of: the piece that a corner belongs to, as far as is known

    def piece(corner: int) -> int:
        while of[corner] != corner:
            of[corner] = corner = of[of[corner]]
        return corner

    def edge(a: int, b: int):  # noqa: ANN202
        low = (min(a, b), max(a, b))
        used[low] = used.get(low, 0) + 1
        of[piece(a)] = piece(b)
        if low not in edges:
            edges[low] = BRepBuilderAPI_MakeEdge(corners[low[0] - 1], corners[low[1] - 1]).Edge()
        return TopoDS.Edge_s(edges[low] if low == (a, b) else edges[low].Reversed())

    faces = []
    for one in range(1, mesh.NbTriangles() + 1):
        a, b, c = mesh.Triangle(one).Get()
        if len({a, b, c}) == 3:  # one without an area closes nothing
            face = BRepBuilderAPI_MakeFace(BRepBuilderAPI_MakeWire(edge(a, b), edge(b, c), edge(c, a)).Wire(), True)
            if face.IsDone():
                faces.append((a, face.Face()))
    if not faces or any(times != 2 for times in used.values()):
        raise ValueError("The STL file that was brought is not closed, so it is no solid. Bring the part as a STEP file.")
    builder, shells = BRep_Builder(), {}
    for corner, face in faces:
        if piece(corner) not in shells:
            shells[piece(corner)] = TopoDS_Shell()
            builder.MakeShell(shells[piece(corner)])
        builder.Add(shells[piece(corner)], face)
    solids = []
    for shell in shells.values():
        shell.Closed(True)
        solid = BRepBuilderAPI_MakeSolid(shell).Solid()
        solids.append(Solid(solid if Solid(solid).volume > 0 else solid.Reversed()))  # inside out, as its triangles were turned
    return Compound(solids).wrapped


def main(argv: list[str], sizes: dict | None = None) -> int:
    """Draw what the request says. ``sizes``: the same program once more, roughly, with these."""

    request_path, result_path = map(Path, argv[1:3])
    try:
        request = json.loads(request_path.read_text(encoding="utf-8"))
        source = request["code"]
        params = request["params"] if sizes is None else sizes
        output = request["stl"]
        ROUNDING_HERE.begin()
        ROUNDING_HERE.apply()
        namespace = {"__builtins__": {**SAFE_BUILTINS, "brought": _brought(request.get("brought") or {})}, "__name__": "custom_cad"}
        exec(compile(source, "<custom CAD>", "exec"), namespace, namespace)  # noqa: S102 - source passed the parent AST policy
        given, parts = namespace["build"](params), None
        if isinstance(given, dict):
            parts = _export_parts(given, output, sizes is not None)
        elif not _export(_solid(given), output, sizes is not None):
            raise ValueError("build123d could not write the STL")
        if sizes is None and request.get("step") and not _step(_named(given, request["name"]), request["step"]):
            raise ValueError("build123d could not write the STEP file")
        result = {"ok": True, "left_sharp": ROUNDING_HERE.left_sharp, "parts": parts}
    except Exception as exc:  # Child sends a structured, parent-sanitised failure only.  # noqa: BLE001
        result = {"ok": False, "exception": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc()}
    beside = result_path.with_suffix(".new")
    beside.write_text(json.dumps(result), encoding="utf-8")
    os.replace(beside, result_path)  # whole or not there: somebody may be waiting for it
    return 0


def wait() -> None:
    """Load the drawing library, which takes longer than most drawings, and draw when the input ends.

    While somebody moves a slider the input stays open, and each line of it holds the sizes for one more rough drawing.
    A box draws one program only: a line can bring sizes, and never another program.
    """

    if sys.platform != "darwin":  # the box doesn't know who you are, and the drawing library asks, to look for your fonts
        os.getlogin = lambda: "nobody"
    if sys.platform == "win32":
        platform.system = lambda: "Windows"  # it would ask a service of Windows, wait for a second, and be refused
    # Finding round shapes in a scan is the one part that needs a machine-learning library. No drawing asks for it.
    scans = types.ModuleType("build123d.brep_from_stl")
    scans.detect_primitives = None  # type: ignore[attr-defined]
    sys.modules[scans.__name__] = scans
    try:
        import build123d  # noqa: F401
        from OCP.BRepMesh import BRepMesh_IncrementalMesh  # noqa: F401
        from OCP.BRepTools import BRepTools  # noqa: F401
        from OCP.StlAPI import StlAPI_Writer  # noqa: F401
    except ImportError:
        pass  # the job says so itself, in its own words
    Path(sys.argv[2]).with_name("ready").touch()
    for line in sys.stdin.buffer:
        main(sys.argv, json.loads(line))


if __name__ == "__main__":
    wait()
    status = main(sys.argv)
    sys.stderr.flush()
    # At once: Python would take half a second to tidy up the drawing library, for a process that is thrown away.
    os._exit(status)
