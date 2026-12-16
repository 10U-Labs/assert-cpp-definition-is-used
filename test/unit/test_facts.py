from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from test_doubles import FakeStore

from assert_cpp_definition_is_used.facts import (
    DECLARED,
    DEFINITIONS,
    EDGES,
    FALLBACKS,
    INITIALIZED,
    NAMED,
    NAMES,
    SITES,
    Definition,
    Graph,
    Ledger,
    Roots,
    Scan,
    Site,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from assert_cpp_definition_is_used.facts import Seen

HEADER = "/work/src/shape.h"
SOURCE = "/work/src/main.cpp"
LISTED = "/work/src/members.inc"
START = Site("a.cpp", 1, 2, "start")
PING = ("c:@F@ping", HEADER, 1, 6, True)
PONG = ("c:@F@pong", SOURCE, 2, 6, True)
SHAPE = ("c:@S@Shape", HEADER, 3, 8, True)
SQUARE = ("c:@S@Square", HEADER, 9, 8, True)
AREA = ("c:@S@Shape@F@area", LISTED, 1, 7, True)
SQUARE_AND_AREA = {"c:@S@Square", "c:@S@Shape@F@area"}


def _definition(path: str, line: int, name: str = "widget") -> Definition:
    return Definition(path=path, line=line, column=1, kind="function", name=name)


def _noted(table: str, key: str, value: object) -> Scan:
    scan = Scan()
    scan.note(table, key, value)
    return scan


def _entity(ledger: Ledger, seen: Seen, *inside: Callable[[], None]) -> None:
    ledger.open()
    ledger.note(NAMES, seen[0], (seen[0],))
    for step in inside:
        step()
    ledger.close(seen, seen[1])


def _names(part: Scan) -> set[str]:
    return set(part.graph.names)


def _square_after_shape(ledger: Ledger) -> None:
    _entity(ledger, SHAPE, lambda: _entity(ledger, AREA))
    ledger.begin()
    _entity(ledger, SQUARE, lambda: ledger.reuse(AREA, LISTED))


@pytest.mark.unit
class TestGraph:
    def test_reaches_its_starts(self) -> None:
        assert Graph().reach(["a"]) == {"a"}

    def test_follows_edges_transitively(self) -> None:
        graph = Graph(edges={"a": {"b"}, "b": {"c"}})
        assert graph.reach(["a"]) == {"a", "b", "c"}

    def test_does_not_walk_edges_backwards(self) -> None:
        graph = Graph(edges={"a": {"b"}})
        assert graph.reach(["b"]) == {"b"}

    def test_falls_back_to_every_entity_of_a_name(self) -> None:
        graph = Graph(fallbacks={"a": {"start"}}, names={"start": {"x", "y"}})
        assert graph.reach(["a"]) == {"a", "x", "y"}

    def test_a_name_nothing_carries_reaches_nothing(self) -> None:
        graph = Graph(fallbacks={"a": {"start"}})
        assert graph.reach(["a"]) == {"a"}

    def test_merge_unions_edges(self) -> None:
        graph = Graph(edges={"a": {"b"}})
        graph.merge(Graph(edges={"a": {"c"}}))
        assert graph.edges == {"a": {"b", "c"}}

    def test_merge_unions_names(self) -> None:
        graph = Graph(names={"start": {"x"}})
        graph.merge(Graph(names={"start": {"y"}, "stop": {"z"}}))
        assert graph.names == {"start": {"x", "y"}, "stop": {"z"}}


@pytest.mark.unit
class TestRoots:
    def test_keys_hold_initialized_variables(self) -> None:
        assert Roots(initialized={"v"}).keys() == {"v"}

    def test_keys_hold_named_roots(self) -> None:
        assert Roots(named={"main": {"m"}}).keys() == {"m"}

    def test_keys_hold_declared_roots(self) -> None:
        assert Roots(declared={"api.h": {"o", "c"}}).keys() == {"o", "c"}

    def test_merge_unions_named_roots(self) -> None:
        roots = Roots(named={"main": {"m"}})
        roots.merge(Roots(named={"main": {"n"}}, initialized={"v"}))
        assert roots.keys() == {"m", "n", "v"}


@pytest.mark.unit
class TestScan:
    def test_dead_leaves_out_what_a_root_reaches(self) -> None:
        result = Scan(definitions={"k": _definition("a.cpp", 1)}, roots=Roots(initialized={"k"}))
        assert not result.dead()

    def test_dead_sorts_by_path_then_line(self) -> None:
        result = Scan(
            definitions={
                "late": _definition("b.cpp", 1, "late"),
                "low": _definition("a.cpp", 9, "low"),
                "high": _definition("a.cpp", 2, "high"),
            }
        )
        assert [d.name for d in result.dead()] == ["high", "low", "late"]

    def test_merge_keeps_the_first_definition(self) -> None:
        result = Scan(definitions={"k": _definition("a.cpp", 1)})
        result.merge(Scan(definitions={"k": _definition("a.cpp", 7)}))
        assert result.definitions["k"].line == 1

    def test_merge_adds_new_definitions(self) -> None:
        result = Scan(definitions={"k": _definition("a.cpp", 1)})
        result.merge(Scan(definitions={"j": _definition("a.cpp", 7)}))
        assert set(result.definitions) == {"j", "k"}

    def test_merge_collects_errors(self) -> None:
        result = Scan(errors=["first"])
        result.merge(Scan(errors=["second"]))
        assert result.errors == ["first", "second"]

    def test_merge_collects_sites(self) -> None:
        result = Scan()
        result.merge(Scan(sites={START}))
        assert result.sites == {START}

    def test_merge_joins_the_graphs(self) -> None:
        result = Scan(roots=Roots(initialized={"a"}))
        result.merge(Scan(graph=Graph(edges={"a": {"b"}})))
        assert result.graph.reach(result.roots.keys()) == {"a", "b"}


@pytest.mark.unit
class TestScanNote:
    def test_keeps_the_first_definition_of_a_key(self) -> None:
        result = _noted(DEFINITIONS, "k", _definition("a.cpp", 1))
        result.note(DEFINITIONS, "k", _definition("a.cpp", 7))
        assert result.definitions["k"].line == 1

    def test_roots_an_initialized_variable(self) -> None:
        assert _noted(INITIALIZED, "v", ()).roots.initialized == {"v"}

    def test_collects_sites(self) -> None:
        assert _noted(SITES, "a.cpp", (START,)).sites == {START}

    def test_links_an_owner_to_its_targets(self) -> None:
        assert _noted(EDGES, "a", ("b", "c")).graph.reach(["a"]) == {"a", "b", "c"}

    def test_lists_an_owner_with_no_targets(self) -> None:
        assert _noted(EDGES, "a", ()).graph.edges == {"a": set()}

    def test_falls_back_by_name(self) -> None:
        assert _noted(FALLBACKS, "a", ("start",)).graph.fallbacks == {"a": {"start"}}

    def test_names_an_entity(self) -> None:
        assert _noted(NAMES, "start", ("x",)).graph.names == {"start": {"x"}}

    def test_roots_a_named_function(self) -> None:
        assert _noted(NAMED, "main", ("m",)).roots.named == {"main": {"m"}}

    def test_roots_a_declared_function(self) -> None:
        assert _noted(DECLARED, "api.h", ("o",)).roots.declared == {"api.h": {"o"}}


@pytest.mark.unit
class TestLedgerFound:
    def test_holds_what_the_unit_noted(self) -> None:
        ledger = Ledger()
        ledger.begin()
        _entity(ledger, PING)
        assert _names(ledger.found()) == {"c:@F@ping"}

    def test_leaves_out_what_an_earlier_unit_noted(self) -> None:
        ledger = Ledger()
        _entity(ledger, PING)
        ledger.begin()
        _entity(ledger, PONG)
        assert _names(ledger.found()) == {"c:@F@pong"}

    def test_leaves_out_an_entity_the_unit_skipped(self) -> None:
        ledger = Ledger()
        _entity(ledger, PING)
        ledger.begin()
        ledger.reuse(PING, HEADER)
        assert ledger.found() == Scan()


@pytest.mark.unit
class TestLedgerParts:
    def test_a_part_holds_an_entity_an_earlier_unit_walked(self) -> None:
        ledger, store = Ledger(), FakeStore()
        _entity(ledger, PING)
        ledger.begin()
        ledger.reuse(PING, HEADER)
        ledger.parts(store.name)
        assert _names(store.named[0]) == {"c:@F@ping"}

    def test_each_file_is_a_part_of_its_own(self) -> None:
        ledger = Ledger()
        _entity(ledger, PING)
        _entity(ledger, PONG)
        assert len(ledger.parts(FakeStore().name)) == 2

    def test_a_member_from_another_file_shares_the_part_of_its_class(self) -> None:
        ledger = Ledger()
        _entity(ledger, SHAPE, lambda: _entity(ledger, AREA))
        assert len(ledger.parts(FakeStore().name)) == 1

    def test_a_member_skipped_inside_a_new_class_stays_in_its_part(self) -> None:
        ledger, store = Ledger(), FakeStore()
        _square_after_shape(ledger)
        ledger.parts(store.name)
        assert _names(store.named[0]) == SQUARE_AND_AREA

    def test_a_class_skipped_later_keeps_the_member_it_skipped(self) -> None:
        ledger, store = Ledger(), FakeStore()
        _square_after_shape(ledger)
        ledger.begin()
        ledger.reuse(SQUARE, HEADER)
        ledger.parts(store.name)
        assert _names(store.named[0]) == SQUARE_AND_AREA

    def test_a_file_touched_alike_again_is_gathered_once(self) -> None:
        ledger, store = Ledger(), FakeStore()
        _entity(ledger, PING)
        ledger.parts(store.name)
        ledger.begin()
        ledger.reuse(PING, HEADER)
        ledger.parts(store.name)
        assert len(store.named) == 1

    def test_a_file_touched_alike_again_keeps_its_name(self) -> None:
        ledger, store = Ledger(), FakeStore()
        _entity(ledger, PING)
        first = ledger.parts(store.name)
        ledger.begin()
        ledger.reuse(PING, HEADER)
        assert ledger.parts(store.name) == first

    def test_reusing_an_entity_never_walked_adds_nothing(self) -> None:
        ledger, store = Ledger(), FakeStore()
        ledger.reuse(PING, HEADER)
        ledger.parts(store.name)
        assert store.named == [Scan()]

    def test_a_unit_that_touched_nothing_has_no_parts(self) -> None:
        ledger = Ledger()
        _entity(ledger, PING)
        ledger.begin()
        assert not ledger.parts(FakeStore().name)
