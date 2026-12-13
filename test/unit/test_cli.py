from __future__ import annotations

import argparse
import os
from contextlib import suppress
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from test_doubles import BINDINGS, LIBCLANG
from test_trees import RUN

from assert_cpp_definition_is_used.cache import Store
from assert_cpp_definition_is_used.cli import (
    DEFAULT_ROOT,
    EXIT_ERROR,
    EXIT_FINDINGS,
    EXIT_SUCCESS,
    Loud,
    Plan,
    announce,
    create_parser,
    describe,
    existing,
    fail,
    listen,
    parse_patterns,
    positive,
    prepare,
    report,
    root_names,
    summarize,
    tally,
    unnamed_roots,
)
from assert_cpp_definition_is_used.facts import Definition, Roots, Scan, Site
from assert_cpp_definition_is_used.scanner import Outcome, Request, ScanError, Unit

if TYPE_CHECKING:
    from test_fixture_types import DatabaseLists, RunCli, ScanBreaks, ScanFinds

DEAD = Definition(path="/elsewhere/a.cpp", line=3, column=6, kind="function", name="ping")
LATER = replace(DEAD, line=9, name="pong")
FOUND = [Unit(path="/work/src/a.cpp", arguments=())]
MISSING = ["--build-dir", "build", "absent"]
BROKEN_WALK = "src/a.cpp: cannot walk: TypeError: boom"
STORE = Store("cache", "id")
UNIT = Unit(path="/elsewhere/src/a.cpp", arguments=())
START = Site("/elsewhere/src/a.cpp", 4, 2, "start")
WARNED = "Warning: falling back to every entity named start: /elsewhere/src/a.cpp:4:2\n"


def _args(*argv: str) -> argparse.Namespace:
    return create_parser().parse_args(["--build-dir", "build", *argv])


REQUEST = Request(
    libclang="libclang.so",
    bindings="/opt/clang",
    trees=("/elsewhere/src",),
    root_names=("main",),
    root_headers=(),
    exclude=(),
)


def _plan(request: Request = REQUEST) -> Plan:
    return Plan(units=[UNIT], request=request, database="build/db.json", listed=[UNIT])


def _printed(capsys: pytest.CaptureFixture[str]) -> str:
    return capsys.readouterr().out


def _complained(capsys: pytest.CaptureFixture[str]) -> str:
    return capsys.readouterr().err


def _finished(*outcomes: Outcome) -> None:
    loud = Loud(1)
    for outcome in outcomes:
        loud.finished(1, UNIT, outcome)


def _dead(*definitions: Definition) -> Scan:
    return Scan(definitions={f"c:@{d.name}": d for d in definitions})


def _prepared(database_lists: DatabaseLists, *argv: str) -> Plan:
    database_lists(FOUND)
    return prepare(_args(*argv))


def _read(database_lists: DatabaseLists, *argv: str) -> tuple[str, list[str], list[str]]:
    reads = database_lists(FOUND)
    prepare(_args(*argv))
    return reads[0]


@pytest.mark.unit
class TestParser:
    def test_positive_reads_a_count(self) -> None:
        assert positive("3") == 3

    def test_positive_refuses_zero(self) -> None:
        with pytest.raises(argparse.ArgumentTypeError):
            positive("0")

    def test_jobs_default_to_the_processors(self) -> None:
        assert _args("src").jobs == (os.cpu_count() or 1)

    def test_roots_default_to_none(self) -> None:
        assert _args("src").roots is None

    def test_roots_repeat(self) -> None:
        assert _args("--root", "a", "--root", "b", "src").roots == ["a", "b"]

    def test_quiet_and_verbose_exclude_each_other(self) -> None:
        with pytest.raises(SystemExit):
            _args("--quiet", "--verbose", "src")

    def test_fail_fast_and_warn_only_exclude_each_other(self) -> None:
        with pytest.raises(SystemExit):
            _args("--fail-fast", "--warn-only", "src")

    def test_parse_patterns_of_nothing_is_empty(self) -> None:
        assert not parse_patterns(None)

    def test_parse_patterns_strips_and_drops_blanks(self) -> None:
        assert parse_patterns(" *.h, ,gen/*,") == ["*.h", "gen/*"]

    def test_root_names_default_to_main(self) -> None:
        assert root_names(None) == [DEFAULT_ROOT]

    def test_root_names_drop_a_leading_scope(self) -> None:
        assert root_names(["::app::run", "main"]) == ["app::run", "main"]

    def test_cache_defaults_to_none(self) -> None:
        assert _args("src").cache is None

    def test_cache_names_a_directory(self) -> None:
        assert _args("--cache", "cache", "src").cache == "cache"


@pytest.mark.unit
class TestExisting:
    def test_refuses_a_missing_path(self) -> None:
        with pytest.raises(ScanError, match="Path not found: absent"):
            existing(["src", "absent"])

    def test_resolves_each_path(self) -> None:
        assert existing(["src", "include"]) == ["/work/src", "/work/include"]


@pytest.mark.unit
class TestPrepare:
    def test_reads_the_database_in_the_build_directory(
        self, database_lists: DatabaseLists
    ) -> None:
        assert _read(database_lists, "src") == ("build", ["/work/src"], [])

    def test_reads_only_the_sources(self, database_lists: DatabaseLists) -> None:
        assert _read(database_lists, "--sources", "src/core", "src")[1] == ["/work/src/core"]

    def test_hands_the_exclusions_to_the_reader(self, database_lists: DatabaseLists) -> None:
        read = _read(database_lists, "--exclude", "b.cpp, *.pb.cc", "src")
        assert read[2] == ["b.cpp", "*.pb.cc"]

    def test_lists_the_units_the_database_holds(self, database_lists: DatabaseLists) -> None:
        assert _prepared(database_lists, "src").units == FOUND

    def test_names_the_database(self, database_lists: DatabaseLists) -> None:
        assert _prepared(database_lists, "src").database == "build/compile_commands.json"

    def test_checks_each_tree(self, database_lists: DatabaseLists) -> None:
        trees = _prepared(database_lists, "src", "include").request.trees
        assert trees == ("/work/src", "/work/include")

    def test_uses_the_libclang_the_bindings_load(self, database_lists: DatabaseLists) -> None:
        assert _prepared(database_lists, "src").request.libclang == LIBCLANG

    def test_uses_a_named_libclang(self, database_lists: DatabaseLists) -> None:
        plan = _prepared(database_lists, "--libclang", "/opt/libclang.so", "src")
        assert plan.request.libclang == "/opt/libclang.so"

    def test_carries_the_bindings_it_found(self, database_lists: DatabaseLists) -> None:
        assert _prepared(database_lists, "src").request.bindings == BINDINGS

    def test_roots_main_by_default(self, database_lists: DatabaseLists) -> None:
        assert _prepared(database_lists, "src").request.root_names == ("main",)

    def test_carries_the_named_roots(self, database_lists: DatabaseLists) -> None:
        plan = _prepared(database_lists, "--root", "::app::run", "src")
        assert plan.request.root_names == ("app::run",)

    def test_resolves_each_root_header(self, database_lists: DatabaseLists) -> None:
        plan = _prepared(database_lists, "--roots-declared-in", "include/api.h", "src")
        assert plan.request.root_headers == ("/work/include/api.h",)

    def test_carries_each_exclusion(self, database_lists: DatabaseLists) -> None:
        plan = _prepared(database_lists, "--exclude", "*.pb.cc", "src")
        assert plan.request.exclude == ("*.pb.cc",)

    def test_opens_no_cache_unless_asked(self, database_lists: DatabaseLists) -> None:
        assert _prepared(database_lists, "src").store is None

    @pytest.mark.usefixtures("memory_files")
    def test_opens_the_cache_it_is_given(self, database_lists: DatabaseLists) -> None:
        store = _prepared(database_lists, "--cache", "cache", "src").store
        assert store is not None and store.directory == "cache"

    def test_refuses_sources_with_no_unit(self, database_lists: DatabaseLists) -> None:
        database_lists([])
        with pytest.raises(ScanError, match="lists no translation unit under src, include"):
            prepare(_args("src", "include"))

    def test_refuses_a_missing_tree(self) -> None:
        with pytest.raises(ScanError, match="Path not found: absent"):
            prepare(_args("absent"))

    def test_refuses_missing_sources(self) -> None:
        with pytest.raises(ScanError, match="Path not found: absent"):
            prepare(_args("--sources", "absent", "src"))


@pytest.mark.unit
class TestUnnamedRoots:
    def test_names_a_root_that_matched_nothing(self) -> None:
        args = _args("--root", "::app::run", "src")
        assert unnamed_roots(args, Scan()) == ["--root ::app::run names nothing"]

    def test_accepts_a_root_that_matched(self) -> None:
        result = Scan(roots=Roots(named={"app::run": {"k"}}))
        assert not unnamed_roots(_args("--root", "::app::run", "src"), result)

    def test_does_not_require_the_default_root(self) -> None:
        assert not unnamed_roots(_args("src"), Scan())

    def test_names_a_header_that_declares_nothing(self) -> None:
        args = _args("--roots-declared-in", "empty.h", "src")
        assert unnamed_roots(args, Scan()) == ["--roots-declared-in empty.h declares no function"]

    def test_accepts_a_header_that_declared_a_function(self) -> None:
        result = Scan(roots=Roots(declared={"/work/api.h": {"k"}}))
        assert not unnamed_roots(_args("--roots-declared-in", "api.h", "src"), result)


@pytest.mark.unit
class TestOutput:
    def test_describe_formats_a_finding(self) -> None:
        assert describe(DEAD) == "/elsewhere/a.cpp:3:6: function ping is reached from no root"

    def test_fail_exits_with_the_error_code(self) -> None:
        with pytest.raises(SystemExit, match=f"^{EXIT_ERROR}$"):
            fail(["broken"])

    def test_fail_prints_each_problem(self, capsys: pytest.CaptureFixture[str]) -> None:
        with suppress(SystemExit):
            fail(["first", "second"])
        assert capsys.readouterr().err == "Error: first\nError: second\n"

    def test_announce_names_the_database(self, capsys: pytest.CaptureFixture[str]) -> None:
        announce(_plan(), 1)
        assert "from build/db.json." in _printed(capsys)

    def test_announce_names_each_root_header(self, capsys: pytest.CaptureFixture[str]) -> None:
        announce(_plan(replace(REQUEST, root_headers=("/elsewhere/api.h",))), 1)
        assert "Roots declared in: /elsewhere/api.h" in _printed(capsys)

    def test_announce_names_the_exclusions(self, capsys: pytest.CaptureFixture[str]) -> None:
        announce(_plan(replace(REQUEST, exclude=("*.pb.cc",))), 1)
        assert "Excluding patterns: *.pb.cc" in _printed(capsys)

    def test_announce_names_the_libclang(self, capsys: pytest.CaptureFixture[str]) -> None:
        announce(_plan(), 1)
        assert "Libclang: libclang.so\n" in _printed(capsys)

    def test_announce_names_the_bindings(self, capsys: pytest.CaptureFixture[str]) -> None:
        announce(_plan(), 1)
        assert "Bindings: /opt/clang\n" in _printed(capsys)

    def test_announce_names_the_cache(self, capsys: pytest.CaptureFixture[str]) -> None:
        announce(replace(_plan(), store=STORE), 1)
        assert "Cache: cache\nJobs: 1\n" in _printed(capsys)

    def test_announce_names_no_cache_unless_given(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        announce(_plan(), 1)
        assert "Cache:" not in _printed(capsys)

    def test_announce_counts_no_more_jobs_than_units(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        announce(_plan(), 8)
        assert "Jobs: 1\n" in _printed(capsys)

    def test_listen_stays_quiet_when_not_verbose(self) -> None:
        assert not isinstance(listen(_args("src"), _plan()), Loud)

    def test_listen_is_loud_when_verbose(self) -> None:
        assert isinstance(listen(_args("--verbose", "src"), _plan()), Loud)

    def test_tally_counts_the_errors(self, capsys: pytest.CaptureFixture[str]) -> None:
        tally(1, ["first", "second"])
        assert "Translation units parsed: 1\nErrors: 2\n" in _printed(capsys)

    def test_summarize_counts_the_warnings(self, capsys: pytest.CaptureFixture[str]) -> None:
        summarize(1, Scan(sites={START}), [])
        assert "Warnings: 1\n" in _printed(capsys)

    def test_summarize_counts_the_findings(self, capsys: pytest.CaptureFixture[str]) -> None:
        summarize(1, Scan(), [DEAD])
        assert "Findings: 1\n  Dead: /elsewhere/a.cpp:3:6" in _printed(capsys)

    def test_report_verbose_summarizes(self, capsys: pytest.CaptureFixture[str]) -> None:
        report(_args("--verbose", "src"), 1, Scan(), [DEAD])
        assert "Translation units parsed: 1" in _printed(capsys)

    def test_report_count_prints_the_count(self, capsys: pytest.CaptureFixture[str]) -> None:
        report(_args("--count", "src"), 1, Scan(), [DEAD, DEAD])
        assert _printed(capsys) == "2\n"

    def test_report_quiet_prints_nothing(self, capsys: pytest.CaptureFixture[str]) -> None:
        report(_args("--quiet", "src"), 1, Scan(), [DEAD])
        assert not _printed(capsys)

    def test_report_lists_each_finding(self, capsys: pytest.CaptureFixture[str]) -> None:
        report(_args("src"), 1, Scan(), [DEAD])
        assert _printed(capsys) == f"{describe(DEAD)}\n"


@pytest.mark.unit
class TestLoud:
    def test_names_a_unit_as_it_starts(self, capsys: pytest.CaptureFixture[str]) -> None:
        Loud(3).started(2, UNIT)
        assert _printed(capsys) == "Parsing [2/3]: /elsewhere/src/a.cpp\n"

    def test_times_a_unit_it_parsed(self, capsys: pytest.CaptureFixture[str]) -> None:
        _finished(Outcome(Scan(), 1.0, 0.5))
        assert _printed(capsys) == (
            "Parsed [1/1]: /elsewhere/src/a.cpp in 1.5s (parse 1.0s, walk 0.5s)\n"
        )

    def test_names_a_unit_that_failed(self, capsys: pytest.CaptureFixture[str]) -> None:
        _finished(Outcome(Scan(errors=["boom"]), 1.0))
        assert _printed(capsys) == "Failed [1/1]: /elsewhere/src/a.cpp in 1.0s with 1 error(s)\n"

    def test_prints_each_error_as_it_comes(self, capsys: pytest.CaptureFixture[str]) -> None:
        _finished(Outcome(Scan(errors=["boom", "bang"])))
        assert _complained(capsys) == "Error: boom\nError: bang\n"

    def test_warns_of_each_fallback_as_it_comes(self, capsys: pytest.CaptureFixture[str]) -> None:
        _finished(Outcome(Scan(sites={START})))
        assert _complained(capsys) == WARNED

    def test_warns_of_a_fallback_only_once(self, capsys: pytest.CaptureFixture[str]) -> None:
        _finished(Outcome(Scan(sites={START})), Outcome(Scan(sites={START})))
        assert _complained(capsys) == WARNED

    def test_names_a_unit_still_being_parsed(self, capsys: pytest.CaptureFixture[str]) -> None:
        Loud(1).waiting(1, UNIT, 30.0)
        assert _printed(capsys) == "Still parsing [1/1]: /elsewhere/src/a.cpp after 30.0s\n"

    def test_names_a_unit_it_reused(self, capsys: pytest.CaptureFixture[str]) -> None:
        Loud(3).reused(2, UNIT, Outcome(Scan()))
        assert _printed(capsys) == "Reused [2/3]: /elsewhere/src/a.cpp from the cache\n"

    def test_warns_of_a_fallback_a_reused_unit_holds(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        Loud(1).reused(1, UNIT, Outcome(Scan(sites={START})))
        assert _complained(capsys) == WARNED

    def test_counts_what_it_pruned(self, capsys: pytest.CaptureFixture[str]) -> None:
        Loud(1).pruned(3)
        assert _printed(capsys) == "Removed 3 file(s) this run did not use from the cache.\n"


@pytest.mark.unit
class TestMain:
    def test_nothing_dead_exits_zero(self, scan_finds: ScanFinds, run_cli: RunCli) -> None:
        scan_finds(_plan(), Scan())
        assert run_cli(RUN)[0] == EXIT_SUCCESS

    def test_a_dead_definition_exits_one(self, scan_finds: ScanFinds, run_cli: RunCli) -> None:
        scan_finds(_plan(), _dead(DEAD))
        assert run_cli(RUN)[0] == EXIT_FINDINGS

    def test_warn_only_exits_zero(self, scan_finds: ScanFinds, run_cli: RunCli) -> None:
        scan_finds(_plan(), _dead(DEAD))
        assert run_cli(["--warn-only", *RUN])[0] == EXIT_SUCCESS

    def test_every_finding_is_reported(self, scan_finds: ScanFinds, run_cli: RunCli) -> None:
        scan_finds(_plan(), _dead(LATER, DEAD))
        assert run_cli(RUN)[1] == f"{describe(DEAD)}\n{describe(LATER)}\n"

    def test_fail_fast_reports_the_first(self, scan_finds: ScanFinds, run_cli: RunCli) -> None:
        scan_finds(_plan(), _dead(LATER, DEAD))
        assert run_cli(["--fail-fast", *RUN])[1] == f"{describe(DEAD)}\n"

    def test_verbose_names_each_unit(self, scan_finds: ScanFinds, run_cli: RunCli) -> None:
        scan_finds(_plan(), Scan())
        assert "Parsing [1/1]: /elsewhere/src/a.cpp\n" in run_cli(["--verbose", *RUN])[1]

    def test_verbose_follows_the_roots(self, scan_finds: ScanFinds, run_cli: RunCli) -> None:
        scan_finds(_plan(), Scan())
        assert "\nFollowing references from the roots.\n" in run_cli(["--verbose", *RUN])[1]

    def test_verbose_counts_the_errors(self, scan_finds: ScanFinds, run_cli: RunCli) -> None:
        scan_finds(_plan(), Scan(errors=["boom"]))
        assert "\nErrors: 1\n" in run_cli(["--verbose", *RUN])[1]

    def test_verbose_prints_an_error_as_it_comes_and_at_the_end(
        self, scan_finds: ScanFinds, run_cli: RunCli
    ) -> None:
        scan_finds(_plan(), Scan(errors=["boom"]))
        assert run_cli(["--verbose", *RUN])[2] == "Error: boom\nError: boom\n"

    def test_scans_with_the_jobs_asked_for(self, scan_finds: ScanFinds, run_cli: RunCli) -> None:
        calls = scan_finds(_plan(), Scan())
        run_cli(["--jobs", "3", *RUN])
        assert calls == [(3, None)]

    def test_scans_with_the_cache_it_opened(self, scan_finds: ScanFinds, run_cli: RunCli) -> None:
        calls = scan_finds(replace(_plan(), store=STORE), Scan())
        run_cli(RUN)
        assert calls[0][1] is STORE

    def test_a_cache_with_merge_is_a_usage_error(self, run_cli: RunCli) -> None:
        assert run_cli(["--cache", "cache", *RUN, "--merge", "a.json"])[0] == EXIT_ERROR

    def test_a_scan_error_exits_two(self, scan_finds: ScanFinds, run_cli: RunCli) -> None:
        scan_finds(_plan(), Scan(errors=["boom"]))
        assert run_cli(RUN)[0] == EXIT_ERROR

    def test_a_scan_error_is_printed(self, scan_finds: ScanFinds, run_cli: RunCli) -> None:
        scan_finds(_plan(), Scan(errors=["boom"]))
        assert run_cli(RUN)[2] == "Error: boom\n"

    def test_a_broken_walk_exits_two(self, scan_breaks: ScanBreaks, run_cli: RunCli) -> None:
        scan_breaks(_plan(), BROKEN_WALK)
        assert run_cli(RUN)[0] == EXIT_ERROR

    def test_a_broken_walk_is_printed(self, scan_breaks: ScanBreaks, run_cli: RunCli) -> None:
        scan_breaks(_plan(), BROKEN_WALK)
        assert run_cli(RUN)[2] == f"Error: {BROKEN_WALK}\n"

    def test_a_root_naming_nothing_exits_two(self, scan_finds: ScanFinds, run_cli: RunCli) -> None:
        scan_finds(_plan(), Scan())
        assert run_cli(["--root", "nowhere", *RUN])[0] == EXIT_ERROR

    def test_a_missing_tree_exits_two(self, run_cli: RunCli) -> None:
        assert run_cli(MISSING)[0] == EXIT_ERROR

    def test_a_missing_tree_is_printed(self, run_cli: RunCli) -> None:
        assert run_cli(MISSING)[2] == "Error: Path not found: absent\n"
