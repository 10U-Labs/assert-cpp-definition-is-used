from __future__ import annotations

import os
from test.samples import (
    BROKEN,
    COMMANDS,
    COROUTINE,
    MALFORMED,
    MISSING_UNIT,
    ROOTS,
    UNREADABLE,
    WIDE,
)
from typing import TYPE_CHECKING

import pytest

from assert_cpp_definition_is_used.scanner import (
    Definition,
    Graph,
    Roots,
    Scan,
    ScanError,
    Site,
    display,
    excluded,
    libclang_arguments,
    load,
    read_units,
    unresolved_name,
    within,
)

if TYPE_CHECKING:
    from pathlib import Path
    from test.runners import WriteTree
    from test.unit.conftest import ScanOf

WIDE_DEAD = {
    "Base",
    "Base::inherited",
    "Boxed",
    "Counter::part",
    "Counter::whole",
    "Derived",
    "Derived::poke",
    "call_helper",
    "corner",
    "helper_dep",
    "kAnonTwo",
    "loop_dependent",
}

WIDE_FALLBACKS = {
    "begin",
    "convert",
    "coroutine_traits",
    "end",
    "helper_dep",
    "inherited",
    "operator!=",
    "operator()",
    "operator*",
    "operator+",
    "operator++",
    "operator+=",
    "operator-",
    "operator<",
    "operator==",
    "operator[]",
    "promise_type",
    "size",
    "stat",
    "value",
}

SOURCE = "/work/src/a.cpp"


def _definition(path: str, line: int, name: str = "widget") -> Definition:
    return Definition(path=path, line=line, column=1, kind="function", name=name)


def _dead_names(result: Scan) -> set[str]:
    return {definition.name for definition in result.dead()}


def _kind_of(result: Scan, name: str) -> str:
    return next(d.kind for d in result.definitions.values() if d.name == name)


def _arguments(*arguments: str) -> tuple[str, ...]:
    return libclang_arguments(["c++", *arguments], "/work", SOURCE)


@pytest.mark.unit
class TestGraph:
    def test_reaches_its_starts(self) -> None:
        assert Graph().reach(["a"]) == {"a"}

    def test_reaches_what_an_edge_names(self) -> None:
        graph = Graph()
        graph.link("a", ["b"])
        assert graph.reach(["a"]) == {"a", "b"}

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
        result.merge(Scan(sites={Site("a.cpp", 1, 2, "start")}))
        assert result.sites == {Site("a.cpp", 1, 2, "start")}

    def test_merge_joins_the_graphs(self) -> None:
        result = Scan(roots=Roots(initialized={"a"}))
        result.merge(Scan(graph=Graph(edges={"a": {"b"}})))
        assert result.graph.reach(result.roots.keys()) == {"a", "b"}


@pytest.mark.unit
class TestPaths:
    def test_a_tree_lies_within_itself(self) -> None:
        assert within("/work/src", ["/work/src"])

    def test_a_file_below_a_tree_lies_within_it(self) -> None:
        assert within("/work/src/a.cpp", ["/work/src"])

    def test_a_sibling_sharing_a_prefix_does_not(self) -> None:
        assert not within("/work/srcs/a.cpp", ["/work/src"])

    def test_no_tree_holds_nothing(self) -> None:
        assert not within("/work/src/a.cpp", [])

    def test_display_shortens_a_path_under_the_working_directory(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        assert display(os.path.join(os.path.realpath(tmp_path), "src", "a.cpp")) == "src/a.cpp"

    def test_display_keeps_a_path_outside_it_absolute(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        assert display("/elsewhere/a.cpp") == "/elsewhere/a.cpp"

    def test_excluded_matches_a_basename(self) -> None:
        assert excluded("/work/src/gen.pb.cc", ["*.pb.cc"])

    def test_excluded_matches_the_shown_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        generated = os.path.join(os.path.realpath(tmp_path), "src", "gen", "a.cpp")
        assert excluded(generated, ["src/gen/*"])

    def test_excluded_needs_a_matching_pattern(self) -> None:
        assert not excluded("/work/src/a.cpp", ["*.h"])


@pytest.mark.unit
class TestLibclangArguments:
    def test_drops_the_compiler_and_the_source(self) -> None:
        assert _arguments("src/a.cpp") == ("-working-directory=/work", "-w")

    def test_drops_compile_only(self) -> None:
        assert "-c" not in _arguments("-c", "src/a.cpp")

    def test_drops_the_output_and_its_name(self) -> None:
        assert _arguments("-o", "a.o", "src/a.cpp") == ("-working-directory=/work", "-w")

    def test_drops_dependency_files(self) -> None:
        assert _arguments("-MD", "-MF", "a.d", "-MT", "a.o", "src/a.cpp")[0] == (
            "-working-directory=/work"
        )

    def test_keeps_a_flag_for_the_parser(self) -> None:
        assert _arguments("-std=c++20", "src/a.cpp")[0] == "-std=c++20"

    def test_keeps_a_flag_value_written_apart(self) -> None:
        assert _arguments("-I", "include", "src/a.cpp")[:2] == ("-I", "include")


@pytest.mark.unit
class TestReadUnits:
    def test_reads_every_listed_file_once(self, write_tree: WriteTree) -> None:
        root = write_tree(COMMANDS)
        units = read_units("build", [os.path.realpath(root / "src")], [])
        assert [os.path.basename(unit.path) for unit in units] == ["a.cpp", "b.cpp"]

    def test_keeps_the_first_entry_for_a_file(self, write_tree: WriteTree) -> None:
        root = write_tree(COMMANDS)
        units = read_units("build", [os.path.realpath(root / "src")], [])
        assert units[0].arguments == ("-std=c++20", "-working-directory=.", "-w")

    def test_splits_a_command_string(self, write_tree: WriteTree) -> None:
        root = write_tree(COMMANDS)
        units = read_units("build", [os.path.realpath(root / "src")], [])
        assert units[1].arguments[:2] == ("-std=c++20", "-Iinclude")

    def test_leaves_out_an_excluded_file(self, write_tree: WriteTree) -> None:
        root = write_tree(COMMANDS)
        units = read_units("build", [os.path.realpath(root / "src")], ["b.cpp"])
        assert len(units) == 1

    def test_leaves_out_a_file_outside_the_sources(self, write_tree: WriteTree) -> None:
        root = write_tree(COMMANDS)
        assert not read_units("build", [os.path.realpath(root / "test")], [])

    def test_a_missing_database_is_an_error(self, write_tree: WriteTree) -> None:
        root = write_tree(COMMANDS)
        with pytest.raises(ScanError, match="Cannot read"):
            read_units("nowhere", [os.path.realpath(root / "src")], [])

    def test_an_unparsable_database_is_an_error(self, write_tree: WriteTree) -> None:
        root = write_tree(UNREADABLE)
        with pytest.raises(ScanError, match="Cannot read"):
            read_units("build", [os.path.realpath(root / "src")], [])

    def test_an_entry_without_a_file_is_an_error(self, write_tree: WriteTree) -> None:
        root = write_tree(MALFORMED)
        with pytest.raises(ScanError, match="malformed entry"):
            read_units("build", [os.path.realpath(root / "src")], [])

    def test_a_database_that_is_not_a_list_is_an_error(self, write_tree: WriteTree) -> None:
        root = write_tree({"build/compile_commands.json": "7\n"})
        with pytest.raises(ScanError, match="malformed entry"):
            read_units("build", [os.path.realpath(root)], [])


@pytest.mark.unit
class TestUnresolvedName:
    def test_names_a_member(self) -> None:
        assert unresolved_name(["t", ".", "frob"]) == "frob"

    def test_names_a_member_through_a_pointer(self) -> None:
        assert unresolved_name(["this", "->", "inherited"]) == "inherited"

    def test_names_a_qualified_member(self) -> None:
        assert unresolved_name(["T", "::", "stat"]) == "stat"

    def test_skips_a_template_argument_list(self) -> None:
        assert unresolved_name(["Base", "<", "T", ">", "::", "value"]) == "value"

    def test_skips_separators_inside_template_arguments(self) -> None:
        assert unresolved_name(["Box", "<", "A", "::", "B", ">", "::", "get"]) == "get"

    def test_closes_two_argument_lists_at_once(self) -> None:
        spellings = ["A", "<", "B", "<", "T", ">>", "::", "get"]
        assert unresolved_name(spellings) == "get"

    def test_skips_the_template_keyword(self) -> None:
        assert unresolved_name(["t", ".", "template", "tmpl", "<", "int", ">"]) == "tmpl"

    def test_a_bare_name_gives_none(self) -> None:
        assert unresolved_name(["produce"]) is None

    def test_a_destructor_gives_none(self) -> None:
        assert unresolved_name(["t", ".", "~", "T"]) is None


@pytest.mark.unit
class TestLoad:
    def test_finds_the_bundled_library(self) -> None:
        assert "libclang" in os.path.basename(load(None))

    def test_keeps_a_named_library(self) -> None:
        bundled = load(None)
        assert load(bundled) == bundled

    def test_a_file_that_is_no_library_is_an_error(self, tmp_path: Path) -> None:
        fake = tmp_path / "libclang.so"
        fake.write_text("not a library\n", encoding="utf-8")
        with pytest.raises(ScanError, match="as libclang"):
            load(str(fake))


@pytest.mark.unit
class TestScanOfWideSample:
    def test_reports_exactly_the_dead_definitions(self, scan_of: ScanOf) -> None:
        assert _dead_names(scan_of(WIDE, 1, ())) == WIDE_DEAD

    def test_falls_back_on_each_dependent_name(self, scan_of: ScanOf) -> None:
        assert {site.name for site in scan_of(WIDE, 1, ()).sites} == WIDE_FALLBACKS

    def test_names_no_fallback_outside_the_trees(self, scan_of: ScanOf) -> None:
        assert "measure" not in {site.name for site in scan_of(WIDE, 1, ()).sites}

    def test_roots_the_variables_initialized_by_a_call(self, scan_of: ScanOf) -> None:
        assert scan_of(WIDE, 1, ()).roots.initialized == {"c:@computed", "c:@via"}

    def test_roots_main(self, scan_of: ScanOf) -> None:
        assert scan_of(WIDE, 1, ()).roots.named == {"main": {"c:@F@main#"}}

    def test_parses_without_errors(self, scan_of: ScanOf) -> None:
        assert not scan_of(WIDE, 1, ()).errors

    def test_keys_a_file_local_function_by_its_file(self, scan_of: ScanOf) -> None:
        keys = scan_of(WIDE, 1, ()).definitions
        assert any(key.endswith("counter.cpp") and "file_local" in key for key in keys)

    def test_names_an_anonymous_namespace(self, scan_of: ScanOf) -> None:
        names = {d.name for d in scan_of(WIDE, 1, ()).definitions.values()}
        assert "(anonymous namespace)::hidden" in names

    def test_labels_a_constructor_template(self, scan_of: ScanOf) -> None:
        assert _kind_of(scan_of(WIDE, 1, ()), "Maker::Maker") == "member function template"

    def test_labels_a_conversion_function(self, scan_of: ScanOf) -> None:
        assert _kind_of(scan_of(WIDE, 1, ()), "Flag::operator bool") == "conversion function"

    def test_labels_a_destructor(self, scan_of: ScanOf) -> None:
        assert _kind_of(scan_of(WIDE, 1, ()), "Counter::~Counter") == "destructor"

    def test_labels_an_explicit_specialization_by_its_own_kind(self, scan_of: ScanOf) -> None:
        kinds = {d.kind for d in scan_of(WIDE, 1, ()).definitions.values() if d.name == "Holder"}
        assert kinds == {"class template", "class template partial specialization", "struct"}

    def test_a_pool_reports_what_one_process_does(self, scan_of: ScanOf) -> None:
        assert _dead_names(scan_of(WIDE, 2, ())) == WIDE_DEAD


@pytest.mark.unit
class TestScanOfOtherSamples:
    def test_a_coroutine_template_reaches_its_promise(self, scan_of: ScanOf) -> None:
        assert not scan_of(COROUTINE, 1, ()).dead()

    def test_a_header_roots_what_it_declares(self, scan_of: ScanOf) -> None:
        assert _dead_names(scan_of(ROOTS, 1, ("include/api.h",))) == {"app::idle", "run"}

    def test_a_named_root_matches_its_qualified_name(self, scan_of: ScanOf) -> None:
        assert set(scan_of(ROOTS, 1, ()).roots.named) == {"app::run"}

    def test_a_parse_error_is_collected(self, scan_of: ScanOf) -> None:
        assert "use of undeclared identifier" in scan_of(BROKEN, 1, ()).errors[0]

    def test_a_missing_source_file_is_collected(self, scan_of: ScanOf) -> None:
        assert "cannot parse" in scan_of(MISSING_UNIT, 1, ()).errors[0]
