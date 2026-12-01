from __future__ import annotations

import json
from dataclasses import astuple, dataclass
from importlib.metadata import version
from typing import TYPE_CHECKING, Any

from .scanner import Definition, Graph, Roots, Scan, ScanError, Site, read_json

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

DISTRIBUTION = "assert-cpp-definition-is-used"
FORMAT = "assert-cpp-definition-is-used scan"


@dataclass(frozen=True)
class Saved:
    path: str
    shard: tuple[int, int]
    units: tuple[str, ...]
    options: dict[str, list[str]]
    scan: Scan


def release() -> str:
    return version(DISTRIBUTION)


def _lists(mapping: dict[str, set[str]]) -> dict[str, list[str]]:
    return {key: sorted(values) for key, values in mapping.items()}


def _sets(mapping: dict[str, list[str]]) -> dict[str, set[str]]:
    return {key: set(values) for key, values in mapping.items()}


def _encode(scan: Scan) -> dict[str, object]:
    return {
        "definitions": {key: astuple(found) for key, found in scan.definitions.items()},
        "edges": _lists(scan.graph.edges),
        "fallbacks": _lists(scan.graph.fallbacks),
        "names": _lists(scan.graph.names),
        "initialized": sorted(scan.roots.initialized),
        "named": _lists(scan.roots.named),
        "declared": _lists(scan.roots.declared),
        "sites": sorted(astuple(site) for site in scan.sites),
    }


def _decode(data: dict[str, Any]) -> Scan:
    return Scan(
        definitions={key: Definition(*row) for key, row in data["definitions"].items()},
        graph=Graph(
            edges=_sets(data["edges"]),
            fallbacks=_sets(data["fallbacks"]),
            names=_sets(data["names"]),
        ),
        roots=Roots(
            initialized=set(data["initialized"]),
            named=_sets(data["named"]),
            declared=_sets(data["declared"]),
        ),
        sites={Site(*row) for row in data["sites"]},
    )


def save(saved: Saved) -> None:
    document = {
        "format": FORMAT,
        "version": release(),
        "shard": saved.shard,
        "units": saved.units,
        "options": saved.options,
        "scan": _encode(saved.scan),
    }
    try:
        with open(saved.path, "w", encoding="utf-8") as handle:
            json.dump(document, handle, sort_keys=True, separators=(",", ":"))
    except OSError as error:
        raise ScanError(f"Cannot write {saved.path}: {error}") from error


def read_saved(path: str) -> Saved:
    data = read_json(path)
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ScanError(f"{path} holds no scan saved by --save")
    current = release()
    if data.get("version") != current:
        raise ScanError(f"{path} was saved by version {data.get('version')}, not {current}")
    try:
        index, count = data["shard"]
        return Saved(
            path=path,
            shard=(int(index), int(count)),
            units=tuple(data["units"]),
            options=dict(data["options"]),
            scan=_decode(data["scan"]),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ScanError(f"{path} holds a malformed scan: {error!r}") from error


def _shown(values: Sequence[str]) -> str:
    return ", ".join(values) or "none"


def _gaps(saved: Sequence[Saved], count: int) -> list[str]:
    problems: list[str] = []
    for index in range(1, count + 1):
        holders = [one.path for one in saved if one.shard[0] == index]
        if not holders:
            problems.append(f"no saved scan is shard {index}/{count}")
        elif len(holders) > 1:
            problems.append(f"shard {index}/{count} is saved more than once: {_shown(holders)}")
    return problems


def disagreements(saved: Sequence[Saved], options: Mapping[str, list[str]]) -> list[str]:
    problems = [
        f"{one.path} was saved with {flag} {_shown(one.options.get(flag, []))}, "
        f"not {_shown(wanted)}"
        for one in saved
        for flag, wanted in options.items()
        if one.options.get(flag, []) != wanted
    ]
    if len({one.units for one in saved}) > 1:
        problems.append("the saved scans split different lists of translation units")
    counts = sorted({one.shard[1] for one in saved})
    if len(counts) > 1:
        shown = ", ".join(str(count) for count in counts)
        problems.append(f"the saved scans are shards of different counts: {shown}")
    else:
        problems.extend(_gaps(saved, counts[0]))
    return problems


def combine(saved: Sequence[Saved]) -> Scan:
    total = Scan()
    for one in sorted(saved, key=lambda kept: kept.shard):
        total.merge(one.scan)
    return total
