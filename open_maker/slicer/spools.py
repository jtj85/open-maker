"""The spools that lie in the filament box of the printer, as the maker's cloud knows them.

Only when somebody switched it on. The key is the one that the slicer got when they signed in there: it is read anew each time, goes
to the maker of the printer and nowhere else, and is never written down or put into a message. Nothing is changed over there."""

from __future__ import annotations

import colorsys
import hashlib
import json
import re
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..engine.errors import MakerError
from ..words import understood

CLOUD = "https://cloud-universe.anycubic.com/p/p/workbench/api"
PROGRAM, EDITION, SEAL = "f9b3528877c94d5c9c5af32245db46ef", "V3.0.0", "0cf75926606049a3937f56b0373b99fb"  # of the slicer itself, the same for everybody
MAX_BYTES = 2_000_000
FRESH_SECONDS = 20.0
LIES_THERE = 5
ALIKE, NOT_FAR = 12.0, 42.0  # how far two colours are apart (CIE 1976): about the same, and still the same by name
_KEY = re.compile(rb"eyJ[\w-]+\.[\w-]+\.[\w-]+")

Spool = dict[str, Any]


def ask(way: str, body: dict[str, Any] | None = None, session: str | None = None) -> Any:
    once, now = str(uuid.uuid4()), str(int(time.time() * 1000))
    sealed = hashlib.md5(f"{PROGRAM}{now}{EDITION}{SEAL}{once}{PROGRAM}".encode(), usedforsecurity=False).hexdigest()
    heads = {"Content-Type": "application/json", "User-Agent": "open-maker", "XX-LANGUAGE": "US", "Xx-Device-Type": "pcf", "Xx-Is-Cn": "1", "Xx-Nonce": once, "Xx-Signature": sealed, "Xx-Timestamp": now, "Xx-Version": EDITION}
    if session:
        heads["XX-Token"] = session
    request = urllib.request.Request(CLOUD + way, json.dumps(body).encode() if body else None, heads)  # noqa: S310 - always the address above
    with urllib.request.urlopen(request, timeout=8) as answer:  # noqa: S310
        said = understood(answer.read(MAX_BYTES))
    return said.get("data") if isinstance(said, dict) and said.get("code") == 1 else None


class Spools:
    """``asks`` is the cloud. A test has one of its own."""

    def __init__(self, asks: Callable[..., Any] = ask) -> None:
        self._asks = asks
        self._lock = threading.Lock()
        self._session: str | None = None
        self._seen: tuple[float, str, list[Spool]] | None = None

    def last(self) -> list[Spool]:
        return self._seen[2] if self._seen else []

    def forget(self) -> None:
        self._session = self._seen = None

    def there(self, folder: Path, printer: str) -> list[Spool]:
        """What lies in the box of this printer: ``slot`` from 1, ``hex``, ``material``, and ``left`` in per cent when it knows that."""

        with self._lock:
            if self._seen and self._seen[1] == printer and time.monotonic() - self._seen[0] < FRESH_SECONDS:
                return self._seen[2]
            try:
                found = self._found(folder, printer)
            except MakerError:
                raise
            except (OSError, ValueError, urllib.error.URLError) as exc:
                raise MakerError(502, "no_spools", "The filament box could not be read. Are you online?") from exc
            self._seen = (time.monotonic(), printer, found)
            return found

    def _found(self, folder: Path, printer: str) -> list[Spool]:
        printers = self._asks("/work/printer/getPrinters", None, self._session) if self._session else None
        if not isinstance(printers, list):
            key = key_in(folder)
            entered = self._asks("/v3/public/loginWithAccessToken", {"device_type": "pcf", "access_token": key}) if key else None
            self._session = entered.get("token") if isinstance(entered, dict) else None
            if not self._session:
                raise MakerError(409, "not_signed_in", "Sign in to your account in Anycubic Slicer Next, open it once, and try it again.")
            printers = self._asks("/work/printer/getPrinters", None, self._session)
        mine = [one for one in printers or [] if isinstance(one, dict) and one.get("model") and printer.startswith(f"{one['model']} ") and isinstance(one.get("id"), int)]
        if not mine:
            raise MakerError(404, "no_box", "This printer isn’t in your Anycubic account.")
        about = self._asks(f"/v2/printer/info?id={mine[0]['id']}", None, self._session)
        boxes = about.get("multi_color_box") if isinstance(about, dict) else None
        return spools_in(boxes)


def key_in(folder: Path) -> str | None:
    """The slicer writes it into its own log when it opens."""

    for file in sorted((folder / "log").glob("debug_*.log"), key=lambda one: one.stat().st_mtime, reverse=True):
        if keys := _KEY.findall(file.read_bytes()):
            return keys[-1].decode()
    return None


def spools_in(boxes: Any) -> list[Spool]:
    found: list[Spool] = []
    for at, box in enumerate(boxes if isinstance(boxes, list) else [boxes]):
        for slot in (box.get("slots") if isinstance(box, dict) else None) or []:
            colour = slot.get("color") if isinstance(slot, dict) else None
            if slot.get("status") != LIES_THERE or not isinstance(colour, list) or len(colour) < 3 or not all(type(one) is int and 0 <= one <= 255 for one in colour[:3]):
                continue
            left = slot.get("consumables_percent")
            number = slot.get("index")
            found.append({"slot": at * 4 + (number if type(number) is int else len(found)) + 1, "hex": "#{:02x}{:02x}{:02x}".format(*colour[:3]), "name": called(*colour[:3]), "material": str(slot.get("type") or "")[:40], "left": left if type(left) is int and 0 < left <= 100 else None})
    return found


def called(r: int, g: int, b: int) -> str:
    """In a list one can only read which is which."""

    hue, strong, light = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    if light < 0.2:
        return "Black"
    if strong < 0.15:
        return "White" if light > 0.88 else "Grey"
    turn = hue * 360
    if light < 0.65 and 10 <= turn < 45:
        return "Brown"
    return next(name for upto, name in ((12, "Red"), (42, "Orange"), (70, "Yellow"), (165, "Green"), (195, "Turquoise"), (255, "Blue"), (295, "Purple"), (340, "Pink"), (361, "Red")) if turn < upto)


def suits(groups: list[dict[str, Any]], spools: list[Spool]) -> list[Spool | None]:
    """A spool for each colour. Each goes to the colour that it is nearest to, so a light grey takes the dark grey and leaves the white to the white."""

    far = sorted((apart(group["hex"], spool["hex"]), g, s) for g, group in enumerate(groups) for s, spool in enumerate(spools) if _family(group["material"]) in ("", _family(spool["material"])))
    got: dict[int, int] = {}
    for most, shared in ((NOT_FAR, False), (ALIKE, True)):
        for distance, g, s in far:
            if distance <= most and g not in got and (shared or s not in got.values()):
                got[g] = s
    return [{**spools[got[g]], "alike": apart(group["hex"], spools[got[g]]["hex"]) <= ALIKE} if g in got else None for g, group in enumerate(groups)]


def _family(material: str) -> str:
    return (re.match(r"[A-Z]*", material.upper()) or [""])[0]


def apart(one: str, other: str) -> float:
    return sum((a - b) ** 2 for a, b in zip(_lab(one), _lab(other), strict=True)) ** 0.5


def _lab(colour: str) -> tuple[float, float, float]:
    r, g, b = (value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in (int(colour[at : at + 2], 16) / 255 for at in (1, 3, 5)))
    x, y, z = ((0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.9505, 0.2126 * r + 0.7152 * g + 0.0722 * b, (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.089)
    x, y, z = (value ** (1 / 3) if value > 0.008856 else 7.787 * value + 16 / 116 for value in (x, y, z))
    return 116 * y - 16, 500 * (x - y), 200 * (y - z)
