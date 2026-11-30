from __future__ import annotations

import argparse
import os
from contextlib import suppress
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from test_trees import BROKEN, CLEAN, COMMANDS, MUTUAL, RUN

from assert_cpp_definition_is_used.cli import (
    DEFAULT_ROOT,
    EXIT_ERROR,
    EXIT_FINDINGS,
    EXIT_SUCCESS,
    Plan,
    announce,
    create_parser,
    describe,
    existing,
    fail,
    parse_patterns,
    positive,
    prepare,
    report,
    root_names,
    summarize,
    unnamed_roots,
)
from assert_cpp_definition_is_used.scanner import (
    Definition,
    Request,
    Roots,
    Scan,
    ScanError,
    Site,
    Unit,
)

if TYPE_CHECKING:
    from pathlib import Path

    from test_fixture_types import RunCli, WriteTree

DEAD = Definition(path="/elsewhere/a.cpp", line=3, column=6, kind="function", name="ping")


def _args(*argv: str) -> argparse.Namespace:
    return create_parser().parse_args(["--build-dir", "build", *argv])


REQUEST = Request(
    libclang="libclang.so",
    trees=("/elsewhere/src",),
    root_names=("main",),
    root_headers=(),
    exclude=(),
)


def _plan(request: Request = REQUEST) -> Plan:
    units = [Unit(path="/elsewhere/src/a.cpp", arguments=())]
    return Plan(units=units, request=request, database="build/db.json")


def _printed(capsys: pytest.CaptureFixture[str]) -> str:
    return capsys.readouterr().out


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


@pytest.mark.unit
class TestPrepare:
    def test_existing_refuses_a_missing_path(self, tmp_path: Path) -> None:
        with pytest.raises(ScanError, match="Path not found"):
            existing([str(tmp_path / "absent")])

    def test_existing_resolves_a_path(self, tmp_path: Path) -> None:
        assert existing([str(tmp_path)]) == [os.path.realpath(tmp_path)]

    def test_lists_the_units(self, write_tree: WriteTree) -> None:
        write_tree(COMMANDS)
        assert len(prepare(_args("src")).units) == 2

    def test_carries_the_roots(self, write_tree: WriteTree) -> None:
        write_tree(COMMANDS)
        assert prepare(_args("--root", "::a::b", "src")).request.root_names == ("a::b",)

    def test_resolves_the_root_headers(self, write_tree: WriteTree) -> None:
        root = write_tree(COMMANDS)
        plan = prepare(_args("--roots-declared-in", "src/a.cpp", "src"))
        assert plan.request.root_headers == (os.path.realpath(root / "src" / "a.cpp"),)

    def test_carries_the_exclusions(self, write_tree: WriteTree) -> None:
        write_tree(COMMANDS)
        assert prepare(_args("--exclude", "b.cpp", "src")).request.exclude == ("b.cpp",)

    def test_refuses_sources_with_no_unit(self, write_tree: WriteTree) -> None:
        write_tree(COMMANDS)
        with pytest.raises(ScanError, match="lists no translation unit"):
            prepare(_args("--sources", "build", "src"))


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
        result = Scan(roots=Roots(declared={os.path.realpath("api.h"): {"k"}}))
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
        announce(_plan())
        assert "from build/db.json." in _printed(capsys)

    def test_announce_names_each_root_header(self, capsys: pytest.CaptureFixture[str]) -> None:
        announce(_plan(replace(REQUEST, root_headers=("/elsewhere/api.h",))))
        assert "Roots declared in: /elsewhere/api.h" in _printed(capsys)

    def test_announce_names_the_exclusions(self, capsys: pytest.CaptureFixture[str]) -> None:
        announce(_plan(replace(REQUEST, exclude=("*.pb.cc",))))
        assert "Excluding patterns: *.pb.cc" in _printed(capsys)

    def test_announce_names_each_unit(self, capsys: pytest.CaptureFixture[str]) -> None:
        announce(_plan())
        assert "Parsing: /elsewhere/src/a.cpp" in _printed(capsys)

    def test_summarize_names_each_fallback(self, capsys: pytest.CaptureFixture[str]) -> None:
        result = Scan(sites={Site("/elsewhere/src/a.cpp", 4, 2, "start")})
        summarize(_plan(), result, [])
        assert "every entity named start: /elsewhere/src/a.cpp:4:2" in _printed(capsys)

    def test_summarize_counts_the_findings(self, capsys: pytest.CaptureFixture[str]) -> None:
        summarize(_plan(), Scan(), [DEAD])
        assert "Findings: 1\n  Dead: /elsewhere/a.cpp:3:6" in _printed(capsys)

    def test_report_verbose_summarizes(self, capsys: pytest.CaptureFixture[str]) -> None:
        report(_args("--verbose", "src"), _plan(), Scan(), [DEAD])
        assert "Translation units parsed: 1" in _printed(capsys)

    def test_report_count_prints_the_count(self, capsys: pytest.CaptureFixture[str]) -> None:
        report(_args("--count", "src"), _plan(), Scan(), [DEAD, DEAD])
        assert _printed(capsys) == "2\n"

    def test_report_quiet_prints_nothing(self, capsys: pytest.CaptureFixture[str]) -> None:
        report(_args("--quiet", "src"), _plan(), Scan(), [DEAD])
        assert not _printed(capsys)

    def test_report_lists_each_finding(self, capsys: pytest.CaptureFixture[str]) -> None:
        report(_args("src"), _plan(), Scan(), [DEAD])
        assert _printed(capsys) == f"{describe(DEAD)}\n"


@pytest.mark.unit
class TestMain:
    def test_a_clean_program_exits_zero(self, write_tree: WriteTree, run_cli: RunCli) -> None:
        write_tree(CLEAN)
        assert run_cli(RUN)[0] == EXIT_SUCCESS

    def test_a_dead_definition_exits_one(self, write_tree: WriteTree, run_cli: RunCli) -> None:
        write_tree(MUTUAL)
        assert run_cli(RUN)[0] == EXIT_FINDINGS

    def test_warn_only_exits_zero(self, write_tree: WriteTree, run_cli: RunCli) -> None:
        write_tree(MUTUAL)
        assert run_cli(["--warn-only", *RUN])[0] == EXIT_SUCCESS

    def test_fail_fast_keeps_the_first_finding(
        self, write_tree: WriteTree, run_cli: RunCli
    ) -> None:
        write_tree(MUTUAL)
        assert run_cli(["--fail-fast", *RUN])[1].count("\n") == 1

    def test_verbose_announces_before_scanning(
        self, write_tree: WriteTree, run_cli: RunCli
    ) -> None:
        write_tree(CLEAN)
        assert "Parsing: src/main.cpp" in run_cli(["--verbose", *RUN])[1]

    def test_a_missing_build_directory_exits_two(
        self, write_tree: WriteTree, run_cli: RunCli
    ) -> None:
        write_tree(CLEAN)
        assert run_cli(["--build-dir", "absent", "src"])[0] == EXIT_ERROR

    def test_a_parse_error_exits_two(self, write_tree: WriteTree, run_cli: RunCli) -> None:
        write_tree(BROKEN)
        assert run_cli(RUN)[0] == EXIT_ERROR

    def test_a_root_naming_nothing_exits_two(
        self, write_tree: WriteTree, run_cli: RunCli
    ) -> None:
        write_tree(CLEAN)
        assert run_cli(["--root", "nowhere", *RUN])[0] == EXIT_ERROR
