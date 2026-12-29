"""Parts that were made elsewhere: an STL or a STEP file from another program, for use in a design.

The file is read in a box first, as every file from elsewhere is. What passes is kept under a name made from its content,
and a design's program asks for it by that name: ``brought("…")``. The box that draws gets a copy, and nothing else.
"""

from __future__ import annotations

import ast
import hashlib
import re
import shutil
import tempfile
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .. import hosted
from .errors import MakerError

if TYPE_CHECKING:
    from .reading import Shape

MOST_BYTES = 60_000_000
NAME = re.compile(r"[0-9a-f]{16}\.(?:stl|step)\Z")
folder: Path | None = None  # where they are kept. The server says so when it starts
designs: Callable[[], Iterable[Path]] = tuple  # the folders of all designs: each keeps a copy of its parts beside its versions
NOT_THEIRS = ("appdata", "library", "programdata", "windows")  # where programs keep their settings and keys


def _theirs(file: Path) -> bool:
    """Among the person's own files, or where programs put what they have just made."""

    file = file.resolve()
    return file.is_relative_to(Path(tempfile.gettempdir()).resolve()) or not any(part.startswith(".") or part.casefold() in NOT_THEIRS for part in file.parts[1:-1])


def _named(file: Path) -> bool:
    """It is what its name says: the name was made from its content."""

    try:
        return not file.is_symlink() and file.stat().st_size <= MOST_BYTES and hashlib.sha256(file.read_bytes()).hexdigest()[:16] == file.stem
    except OSError:
        return False


def keep(code: str, beside: Path) -> None:
    """A copy of each part goes with the version that uses it, so the design draws on another computer as well."""

    for name in asked_for(code):
        if NAME.match(name) and folder and (folder / name).is_file():
            shutil.copyfile(folder / name, beside / name)


def _found(name: str) -> Path | None:
    """Here, or in a design that came from elsewhere with its parts."""

    if not NAME.match(name) or folder is None:
        return None
    if not (folder / name).is_file():
        for copy in (copy for design in designs() for copy in design.glob(f"*/{name}")):
            if _named(copy):
                folder.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(copy, folder / name)
                break
    return folder / name if (folder / name).is_file() else None


def bring(path: Any) -> tuple[str, Shape]:
    """Its name from now on, and its sizes."""

    from . import reading  # it needs the box, and the box needs this

    if hosted.on() or folder is None:
        raise MakerError(403, "not_here", "Files can't be brought from a path here. The person can add the file to their message.")
    file = Path(path.strip().strip("“”\"")) if isinstance(path, str) else Path()
    ending = file.suffix.lower().removeprefix(".")
    kind = {"stp": "step"}.get(ending, ending)
    if kind not in ("stl", "step"):
        raise MakerError(415, "unknown_kind", "Only an STL or a STEP file can be brought.")
    if not file.is_absolute() or not file.is_file() or not _theirs(file):
        raise MakerError(404, "no_file", "There is no file at this path among the person's own files. Give its full path.")
    if file.stat().st_size > MOST_BYTES:
        raise MakerError(413, "too_large", f"It is larger than {MOST_BYTES // 1_000_000} MB.")
    shape = reading.model(file, kind)
    name = f"{hashlib.sha256(file.read_bytes()).hexdigest()[:16]}.{kind}"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(file, folder / name)
    return name, shape


def asked_for(code: str) -> list[str]:
    """The names that a program gives to ``brought``."""

    calls = (node for node in ast.walk(ast.parse(code)) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "brought")
    return sorted({one.value for call in calls for one in call.args[:1] if isinstance(one, ast.Constant) and isinstance(one.value, str)})


def hand_over(code: str, into: Path) -> dict[str, str]:
    """A copy of each part that the program asks for, beside its request."""

    copies = {}
    for name in asked_for(code):
        kept = _found(name)
        if kept is None:
            raise MakerError(422, "no_part", f"There is no part “{name[:40]}” on this computer. Bring its file with `bring_part`, and use the name that it gives.")
        copies[name] = shutil.copyfile(kept, into / name).as_posix()
    return copies
