from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest
from test_doubles import (
    BINDINGS,
    LIBCLANG,
    NOT_A_LIBRARY,
    TOO_OLD,
    FakeCursor,
    FakeLocation,
    K,
    LoadFailure,
    Recorder,
    entity,
    translation_unit,
)

from assert_cpp_definition_is_used.scanner import (
    Definition,
    Graph,
    Library,
    Request,
    Roots,
    Scan,
    ScanError,
    Site,
    Unit,
    display,
    excluded,
    libclang_arguments,
    load,
    read_units,
    scan,
    scan_in_worker,
    start_worker,
    unresolved_name,
    within,
)

if TYPE_CHECKING:
    from clang.cindex import Cursor
    from test_doubles import FakePool
    from test_fixture_types import (
        BindingsAt,
        DatabaseHolds,
        LibclangAnswers,
        Parses,
        ReadingRaises,
    )

SOURCE = "/work/src/a.cpp"
SOURCES = ["/work/src"]
A_FIRST = {
    "directory": "/work",
    "file": "src/a.cpp",
    "arguments": ["c++", "-std=c++20", "-c", "src/a.cpp"],
}
A_AGAIN = {"directory": "/work", "file": "src/a.cpp", "arguments": ["c++", "-O2", "src/a.cpp"]}
B_COMMAND = {
    "directory": "/work",
    "file": "src/b.cpp",
    "command": "c++ -std=c++20 -Iinclude -c src/b.cpp -o b.o",
}
LISTED = [B_COMMAND, A_FIRST, A_AGAIN]
TEMPLATE = entity(K.CLASS_TEMPLATE, "Box")
INCREMENT = FakeCursor(K.UNARY_OPERATOR)
PLUS = FakeCursor(K.BINARY_OPERATOR)
NAMED = "/opt/llvm/lib/libclang.so"
REQUEST = Request(
    libclang=LIBCLANG,
    bindings=BINDINGS,
    trees=("/work/src",),
    root_names=("main",),
    root_headers=(),
    exclude=("*.pb.cc",),
)
UNITS = [Unit(f"/work/src/{name}.cpp", ()) for name in ("a", "b", "c")]
HEARD_IN_TURN = [
    ("started", 1),
    ("started", 2),
    ("finished", 1),
    ("started", 3),
    ("finished", 2),
    ("finished", 3),
]


def _definition(path: str, line: int, name: str = "widget") -> Definition:
    return Definition(path=path, line=line, column=1, kind="function", name=name)


def _arguments(*arguments: str) -> tuple[str, ...]:
    return libclang_arguments(["c++", *arguments], "/work", SOURCE)


def _cursor(fake: FakeCursor) -> Cursor:
    return cast("Cursor", fake)


def _paths(units: list[Unit]) -> list[str]:
    return [unit.path for unit in units]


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

    def test_display_shortens_a_path_under_the_working_directory(self) -> None:
        assert display("/work/src/a.cpp") == "src/a.cpp"

    def test_display_keeps_a_path_outside_it_absolute(self) -> None:
        assert display("/elsewhere/a.cpp") == "/elsewhere/a.cpp"

    def test_excluded_matches_a_basename(self) -> None:
        assert excluded("/work/src/gen.pb.cc", ["*.pb.cc"])

    def test_excluded_matches_the_shown_path(self) -> None:
        assert excluded("/work/src/gen/a.cpp", ["src/gen/*"])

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
class TestReadUnitsFromEntries:
    def test_lists_each_file_once_in_order(self, database_holds: DatabaseHolds) -> None:
        database_holds(LISTED)
        assert _paths(read_units("build", SOURCES, [])) == ["/work/src/a.cpp", "/work/src/b.cpp"]

    def test_the_first_entry_for_a_file_wins(self, database_holds: DatabaseHolds) -> None:
        database_holds(LISTED)
        first = read_units("build", SOURCES, [])[0]
        assert first.arguments == ("-std=c++20", "-working-directory=/work", "-w")

    def test_a_command_string_is_split(self, database_holds: DatabaseHolds) -> None:
        database_holds(LISTED)
        split = read_units("build", SOURCES, [])[1]
        assert split.arguments == ("-std=c++20", "-Iinclude", "-working-directory=/work", "-w")

    def test_an_excluded_file_is_left_out(self, database_holds: DatabaseHolds) -> None:
        database_holds(LISTED)
        assert _paths(read_units("build", SOURCES, ["b.cpp"])) == ["/work/src/a.cpp"]

    def test_a_file_outside_the_sources_is_left_out(self, database_holds: DatabaseHolds) -> None:
        database_holds(LISTED)
        assert not read_units("build", ["/work/test"], [])

    def test_an_entry_with_no_file_is_malformed(self, database_holds: DatabaseHolds) -> None:
        database_holds([{"directory": "/work", "arguments": ["c++"]}])
        with pytest.raises(ScanError, match="holds a malformed entry"):
            read_units("build", SOURCES, [])

    def test_an_entry_with_no_command_is_malformed(self, database_holds: DatabaseHolds) -> None:
        database_holds([{"directory": "/work", "file": "src/a.cpp"}])
        with pytest.raises(ScanError, match="holds a malformed entry"):
            read_units("build", SOURCES, [])

    def test_a_database_that_is_no_list_is_malformed(self, database_holds: DatabaseHolds) -> None:
        database_holds({"directory": "/work"})
        with pytest.raises(ScanError, match="holds a malformed entry"):
            read_units("build", SOURCES, [])


@pytest.mark.unit
class TestReadUnitsFailing:
    def test_a_database_that_cannot_be_opened_is_named(
        self, reading_raises: ReadingRaises
    ) -> None:
        reading_raises(FileNotFoundError("No such file or directory"))
        with pytest.raises(ScanError, match="Cannot read build/compile_commands.json"):
            read_units("build", SOURCES, [])

    def test_a_database_that_is_no_json_cannot_be_read(
        self, reading_raises: ReadingRaises
    ) -> None:
        reading_raises(ValueError("Expecting value: line 1 column 1"))
        with pytest.raises(ScanError, match="Expecting value"):
            read_units("build", SOURCES, [])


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
    def test_uses_the_library_the_bindings_load_by_default(self, bindings_at: BindingsAt) -> None:
        bindings_at(BINDINGS)
        assert load(None) == (LIBCLANG, BINDINGS)

    def test_keeps_a_named_library(self, bindings_at: BindingsAt) -> None:
        bindings_at(BINDINGS)
        assert load(NAMED) == (NAMED, BINDINGS)

    def test_points_the_bindings_at_the_library(self, bindings_at: BindingsAt) -> None:
        config = bindings_at(BINDINGS)
        load(NAMED)
        assert config.library_file == NAMED

    def test_skips_the_version_check_of_the_bindings(self, bindings_at: BindingsAt) -> None:
        config = bindings_at(BINDINGS)
        load(None)
        assert config.compatibility_check is False

    def test_a_file_that_is_no_library_is_an_error(self, bindings_at: BindingsAt) -> None:
        bindings_at(BINDINGS)
        with pytest.raises(ScanError, match=f"Cannot use {NOT_A_LIBRARY} as libclang"):
            load(NOT_A_LIBRARY)

    def test_a_library_missing_a_function_is_an_error(self, bindings_at: BindingsAt) -> None:
        bindings_at(BINDINGS)
        with pytest.raises(ScanError, match="clang_getCursorUnaryOperatorKind"):
            load(TOO_OLD)

    def test_no_bindings_beside_a_named_library_is_an_error(
        self, bindings_at: BindingsAt
    ) -> None:
        bindings_at(None)
        with pytest.raises(ScanError, match=f"^Cannot find clang's Python bindings beside {NAMED}"):
            load(NAMED)

    def test_no_bindings_on_the_python_path_is_an_error(self, bindings_at: BindingsAt) -> None:
        bindings_at(None)
        with pytest.raises(ScanError, match="^Cannot find clang's Python bindings on the Python"):
            load(None)

    def test_says_how_to_install_the_bindings(self, bindings_at: BindingsAt) -> None:
        bindings_at(None)
        with pytest.raises(ScanError, match="install the ones that ship with the LLVM"):
            load(NAMED)


@pytest.mark.unit
class TestLibrary:
    def test_names_the_template_a_cursor_comes_from(
        self, libclang_answers: LibclangAnswers
    ) -> None:
        cindex = libclang_answers(TEMPLATE, 0, 0)
        assert Library(LIBCLANG, cindex).specialized(_cursor(PLUS)) is TEMPLATE

    def test_names_the_template_through_bindings_that_pass_a_cursor(
        self, libclang_answers_to_newer_bindings: LibclangAnswers
    ) -> None:
        cindex = libclang_answers_to_newer_bindings(TEMPLATE, 0, 0)
        assert Library(LIBCLANG, cindex).specialized(_cursor(PLUS)) is TEMPLATE

    def test_spells_a_unary_operator(self, libclang_answers: LibclangAnswers) -> None:
        cindex = libclang_answers(None, 6, 3)
        assert Library(LIBCLANG, cindex).operator(_cursor(INCREMENT)) == "operator++"

    def test_spells_a_binary_operator(self, libclang_answers: LibclangAnswers) -> None:
        cindex = libclang_answers(None, 6, 3)
        assert Library(LIBCLANG, cindex).operator(_cursor(PLUS)) == "operator+"

    def test_an_operator_kind_it_does_not_know_has_no_name(
        self, libclang_answers: LibclangAnswers
    ) -> None:
        cindex = libclang_answers(None, 0, 0)
        assert Library(LIBCLANG, cindex).operator(_cursor(PLUS)) is None

    def test_catches_what_the_bindings_raise_when_a_parse_fails(
        self, libclang_answers: LibclangAnswers
    ) -> None:
        cindex = libclang_answers(None, 0, 0)
        assert Library(LIBCLANG, cindex).failure is LoadFailure


@pytest.mark.unit
class TestWorker:
    def test_walks_the_unit_it_is_handed(self, parses: Parses) -> None:
        parses({UNITS[0].path: translation_unit(entity(K.FUNCTION_DECL, "ping"))})
        start_worker(REQUEST)
        assert set(scan_in_worker(UNITS[0]).scan.graph.names) == {"ping"}

    def test_walks_an_entity_once_across_its_units(self, parses: Parses) -> None:
        ping = entity(K.FUNCTION_DECL, "ping")
        parses({unit.path: translation_unit(ping) for unit in UNITS[:2]})
        start_worker(REQUEST)
        scan_in_worker(UNITS[0])
        assert not scan_in_worker(UNITS[1]).scan.graph.names

    def test_collects_what_a_unit_fails_on(self, parses: Parses) -> None:
        parses({UNITS[1].path: LoadFailure("Error parsing translation unit.")})
        start_worker(REQUEST)
        assert scan_in_worker(UNITS[1]).scan.errors == [
            "src/b.cpp: cannot parse: Error parsing translation unit."
        ]

    def test_reports_a_definition_where_libclang_puts_it(self, parses: Parses) -> None:
        where = FakeLocation("/work/src/a.cpp", 4, 6)
        ping = entity(K.FUNCTION_DECL, "ping", at=where, definition=True)
        parses({UNITS[0].path: translation_unit(ping)})
        start_worker(REQUEST)
        assert scan_in_worker(UNITS[0]).scan.definitions["c:@ping"] == Definition(
            path="/work/src/a.cpp", line=4, column=6, kind="function", name="ping"
        )


@pytest.mark.unit
@pytest.mark.usefixtures("pools")
class TestScanPool:
    def test_one_job_scans_on_a_thread_of_this_process(self, pools: list[FakePool]) -> None:
        scan(UNITS, REQUEST, 1)
        assert pools[0].kind == "thread"

    def test_one_job_scans_every_unit_in_turn(self) -> None:
        assert scan(UNITS, REQUEST, 1).errors == _paths(UNITS)

    def test_two_jobs_merge_the_units_in_their_order(self) -> None:
        assert scan(UNITS, REQUEST, 2).errors == _paths(UNITS)

    def test_two_jobs_start_two_workers(self, pools: list[FakePool]) -> None:
        scan(UNITS, REQUEST, 2)
        assert pools[0].max_workers == 2

    def test_the_workers_are_spawned(self, pools: list[FakePool]) -> None:
        scan(UNITS, REQUEST, 2)
        assert pools[0].mp_context.get_start_method() == "spawn"

    def test_each_worker_starts_from_the_request(self, pools: list[FakePool]) -> None:
        scan(UNITS, REQUEST, 2)
        assert pools[0].initargs == (REQUEST,)

    def test_more_jobs_than_units_scan_on_a_thread(self, pools: list[FakePool]) -> None:
        scan(UNITS[:1], REQUEST, 4)
        assert pools[0].kind == "thread"

    def test_a_walk_that_breaks_stops_the_scan(self) -> None:
        with pytest.raises(ScanError, match="broken.cpp: cannot walk"):
            scan([Unit("/work/src/broken.cpp", ())], REQUEST, 1)


@pytest.mark.unit
@pytest.mark.usefixtures("pools")
class TestScanProgress:
    def test_hears_each_unit_start_and_finish_in_turn(self) -> None:
        progress = Recorder()
        scan(UNITS, REQUEST, 2, progress)
        assert progress.heard == HEARD_IN_TURN

    def test_hears_no_more_units_at_once_than_jobs(self) -> None:
        progress = Recorder()
        scan(UNITS, REQUEST, 1, progress)
        assert progress.heard[:3] == [("started", 1), ("finished", 1), ("started", 2)]

    @pytest.mark.usefixtures("stalls")
    def test_hears_each_running_unit_when_none_finishes_in_time(self) -> None:
        progress = Recorder()
        scan(UNITS, REQUEST, 2, progress)
        assert progress.heard[2:4] == [("waiting", 1), ("waiting", 2)]

    @pytest.mark.usefixtures("stalls")
    def test_a_stall_no_one_hears_changes_nothing(self) -> None:
        assert scan(UNITS, REQUEST, 2).errors == _paths(UNITS)
