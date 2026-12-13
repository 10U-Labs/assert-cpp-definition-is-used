from __future__ import annotations

import hashlib
import json
import os
import re
from contextlib import suppress
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .facts import Scan, decode, encode
from .scanner import ScanError, read_json
from .shards import release

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from .scanner import Request, Unit

FORMAT = "assert-cpp-definition-is-used cache"
UNITS = "units"
PARTS = "parts"
OURS = re.compile(r"[0-9a-f]{64}\.json")


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _text(document: object) -> str:
    return json.dumps(document, sort_keys=True, separators=(",", ":"))


def _digest(path: str) -> str | None:
    try:
        with open(path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()
    except OSError:
        return None


def _write(path: str, text: str) -> None:
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    except OSError as error:
        raise ScanError(f"Cannot write {path}: {error}") from error


@dataclass(frozen=True)
class Listed:
    files: Mapping[str, object] = field(default_factory=dict)
    parts: tuple[str, ...] = ()


@dataclass
class Store:
    directory: str
    identity: str
    digests: dict[str, str | None] = field(default_factory=dict)
    recalled: set[str] = field(default_factory=set)

    def digest(self, path: str) -> str | None:
        if path not in self.digests:
            self.digests[path] = _digest(path)
        return self.digests[path]

    def name(self, part: Scan) -> str:
        text = _text(encode(part))
        name = _hash(text)
        path = self._where(PARTS, name)
        if not os.path.exists(path):
            _write(path, text)
        return name

    def keep(self, unit: Unit, read: Sequence[str], parts: Sequence[str]) -> None:
        files = {path: self.digest(path) for path in read}
        _write(self._entry(unit), _text({"files": files, "parts": list(parts)}))

    def recall(self, unit: Unit) -> Scan | None:
        listed = self._listed(unit)
        if not self._unchanged(listed.files):
            return None
        fresh = [name for name in listed.parts if name not in self.recalled]
        parts = [self._part(name) for name in fresh]
        whole = [part for part in parts if part is not None]
        if len(whole) < len(parts):
            return None
        found = Scan()
        for part in whole:
            found.merge(part)
        self.recalled.update(fresh)
        return found

    def prune(self, units: Sequence[Unit]) -> int:
        kept: dict[str, set[str]] = {UNITS: set(), PARTS: set()}
        for unit in units:
            kept[UNITS].add(os.path.basename(self._entry(unit)))
            kept[PARTS].update(f"{name}.json" for name in self._listed(unit).parts)
        removed = 0
        try:
            for folder, names in kept.items():
                where = os.path.join(self.directory, folder)
                for stale in sorted(set(filter(OURS.fullmatch, os.listdir(where))) - names):
                    os.remove(os.path.join(where, stale))
                    removed += 1
        except OSError as error:
            raise ScanError(f"Cannot clear {self.directory}: {error}") from error
        return removed

    def _where(self, folder: str, name: str) -> str:
        return os.path.join(self.directory, folder, f"{name}.json")

    def _entry(self, unit: Unit) -> str:
        return self._where(UNITS, _hash(_text([self.identity, unit.path, unit.arguments])))

    def _listed(self, unit: Unit) -> Listed:
        try:
            entry = read_json(self._entry(unit))
            return Listed(dict(entry["files"]), tuple(str(name) for name in entry["parts"]))
        except (ScanError, KeyError, TypeError, ValueError):
            return Listed()

    def _unchanged(self, files: Mapping[str, object]) -> bool:
        return bool(files) and all(
            known is not None and self.digest(path) == known for path, known in files.items()
        )

    def _part(self, name: str) -> Scan | None:
        path = self._where(PARTS, name)
        try:
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            if _hash(text) != name:
                raise ValueError(f"{path} does not hold the part it is named for")
            return decode(json.loads(text))
        except (OSError, ValueError, KeyError, TypeError):
            with suppress(OSError):
                os.remove(path)
            return None


def open_store(directory: str, request: Request) -> Store:
    try:
        for folder in (UNITS, PARTS):
            os.makedirs(os.path.join(directory, folder), exist_ok=True)
    except OSError as error:
        raise ScanError(f"Cannot use {directory} as a cache: {error}") from error
    tools = (request.libclang, os.path.join(request.bindings, "cindex.py"))
    settings = (request.trees, request.root_names, request.root_headers, request.exclude)
    identity = _hash(_text([FORMAT, release(), *map(_digest, tools), *settings]))
    return Store(directory, identity)
