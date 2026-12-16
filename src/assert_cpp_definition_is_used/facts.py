from __future__ import annotations

from dataclasses import astuple, dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

DEFINITIONS = "definitions"
EDGES = "edges"
FALLBACKS = "fallbacks"
NAMES = "names"
INITIALIZED = "initialized"
NAMED = "named"
DECLARED = "declared"
SITES = "sites"
GRAPH_TABLES = frozenset({EDGES, FALLBACKS, NAMES})

Fact = tuple[str, str, Any]
Span = tuple[int, int]
Seen = tuple[str, str, int, int, bool]


@dataclass(frozen=True)
class Definition:
    path: str
    line: int
    column: int
    kind: str
    name: str


@dataclass(frozen=True)
class Site:
    path: str
    line: int
    column: int
    name: str


def _merge_sets(into: dict[str, set[str]], other: dict[str, set[str]]) -> None:
    for key, values in other.items():
        into.setdefault(key, set()).update(values)


@dataclass
class Graph:
    edges: dict[str, set[str]] = field(default_factory=dict)
    fallbacks: dict[str, set[str]] = field(default_factory=dict)
    names: dict[str, set[str]] = field(default_factory=dict)

    def merge(self, other: Graph) -> None:
        _merge_sets(self.edges, other.edges)
        _merge_sets(self.fallbacks, other.fallbacks)
        _merge_sets(self.names, other.names)

    def _targets(self, key: str) -> set[str]:
        targets = set(self.edges.get(key, ()))
        for name in self.fallbacks.get(key, ()):
            targets.update(self.names.get(name, ()))
        return targets

    def reach(self, starts: Iterable[str]) -> set[str]:
        reached = set(starts)
        pending = list(reached)
        while pending:
            fresh = self._targets(pending.pop()) - reached
            reached.update(fresh)
            pending.extend(fresh)
        return reached


@dataclass
class Roots:
    initialized: set[str] = field(default_factory=set)
    named: dict[str, set[str]] = field(default_factory=dict)
    declared: dict[str, set[str]] = field(default_factory=dict)

    def merge(self, other: Roots) -> None:
        self.initialized.update(other.initialized)
        _merge_sets(self.named, other.named)
        _merge_sets(self.declared, other.declared)

    def keys(self) -> set[str]:
        keys = set(self.initialized)
        for found in (*self.named.values(), *self.declared.values()):
            keys.update(found)
        return keys


@dataclass
class Scan:
    definitions: dict[str, Definition] = field(default_factory=dict)
    graph: Graph = field(default_factory=Graph)
    roots: Roots = field(default_factory=Roots)
    sites: set[Site] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)

    def note(self, table: str, key: str, value: Any) -> None:
        if table == DEFINITIONS:
            self.definitions.setdefault(key, value)
        elif table == INITIALIZED:
            self.roots.initialized.add(key)
        elif table == SITES:
            self.sites.update(value)
        else:
            holder = self.graph if table in GRAPH_TABLES else self.roots
            getattr(holder, table).setdefault(key, set()).update(value)

    def merge(self, other: Scan) -> None:
        for key, definition in other.definitions.items():
            self.definitions.setdefault(key, definition)
        self.graph.merge(other.graph)
        self.roots.merge(other.roots)
        self.sites.update(other.sites)
        self.errors.extend(other.errors)

    def dead(self) -> list[Definition]:
        reached = self.graph.reach(self.roots.keys())
        found = (d for key, d in self.definitions.items() if key not in reached)
        return sorted(found, key=lambda d: (d.path, d.line, d.column, d.name))


def _gathered(facts: Sequence[Fact], spans: Iterable[Span]) -> Scan:
    gathered = Scan()
    for start, end in spans:
        for index in range(start, end):
            gathered.note(*facts[index])
    return gathered


class Ledger:
    def __init__(self) -> None:
        self.facts: list[Fact] = []
        self.spans: dict[Seen, tuple[Span, ...]] = {}
        self.named: dict[tuple[Span, ...], str] = {}
        self.touched: dict[str, list[Span]] = {}
        self.opened: list[tuple[int, list[Span]]] = []
        self.begun = 0

    def begin(self) -> None:
        self.begun = len(self.facts)
        self.touched = {}

    def note(self, table: str, key: str, value: object) -> None:
        self.facts.append((table, key, value))

    def open(self) -> None:
        self.opened.append((len(self.facts), []))

    def close(self, seen: Seen, path: str) -> None:
        start, inner = self.opened.pop()
        spans = ((start, len(self.facts)), *inner)
        self.spans[seen] = spans
        self._touch(path, inner if self.opened else spans)

    def reuse(self, seen: Seen, path: str) -> None:
        self._touch(path, self.spans.get(seen, ()))

    def _touch(self, path: str, spans: Iterable[Span]) -> None:
        if self.opened:
            self.opened[-1][1].extend(spans)
        else:
            self.touched.setdefault(path, []).extend(spans)

    def found(self) -> Scan:
        return _gathered(self.facts, ((self.begun, len(self.facts)),))

    def parts(self, name: Callable[[Scan], str]) -> list[str]:
        names: set[str] = set()
        for spans in self.touched.values():
            signature = tuple(sorted(set(spans)))
            if signature not in self.named:
                self.named[signature] = name(_gathered(self.facts, signature))
            names.add(self.named[signature])
        return sorted(names)


def _lists(mapping: dict[str, set[str]]) -> dict[str, list[str]]:
    return {key: sorted(values) for key, values in mapping.items()}


def _sets(mapping: dict[str, list[str]]) -> dict[str, set[str]]:
    return {key: set(values) for key, values in mapping.items()}


def encode(scan: Scan) -> dict[str, object]:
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


def decode(data: dict[str, Any]) -> Scan:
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
