from __future__ import annotations

import os
import runpy
import sys
from typing import TYPE_CHECKING

import pytest
from test_trees import (
    BROKEN,
    CLEAN,
    COMMANDS,
    DECLARED_RUN,
    MALFORMED,
    MISSING_UNIT,
    MUTUAL,
    NAMED_RUN,
    POOL_RUN,
    ROOTS,
    RUN,
    UNREADABLE,
    WIDE,
    WIDE_RUN,
)

from assert_cpp_definition_is_used.bindings import find
from assert_cpp_definition_is_used.cli import EXIT_ERROR, EXIT_FINDINGS, EXIT_SUCCESS

if TYPE_CHECKING:
    from test_fixture_types import ExitCodeOf, RunCli, StderrOf, StdoutOf, WriteTree

PING = "src/main.cpp:2:6: function ping is reached from no root\n"
BEGIN_FALLBACK = "every entity named begin: src/main.cpp:117:3"


@pytest.mark.integration
class TestOutputSwitches:
    def test_findings_exit_one(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(MUTUAL, RUN) == EXIT_FINDINGS

    def test_a_clean_program_exits_zero(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(CLEAN, RUN) == EXIT_SUCCESS

    def test_a_clean_program_prints_nothing(self, stdout_of: StdoutOf) -> None:
        assert not stdout_of(CLEAN, RUN)

    def test_quiet_prints_nothing(self, stdout_of: StdoutOf) -> None:
        assert not stdout_of(MUTUAL, ["--quiet", *RUN])

    def test_quiet_still_exits_one(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(MUTUAL, ["--quiet", *RUN]) == EXIT_FINDINGS

    def test_count_prints_how_many(self, stdout_of: StdoutOf) -> None:
        assert stdout_of(MUTUAL, ["--count", *RUN]) == "2\n"

    def test_fail_fast_prints_the_first_finding(self, stdout_of: StdoutOf) -> None:
        assert stdout_of(MUTUAL, ["--fail-fast", *RUN]) == PING

    def test_warn_only_exits_zero(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(MUTUAL, ["--warn-only", *RUN]) == EXIT_SUCCESS

    def test_warn_only_still_reports(self, stdout_of: StdoutOf) -> None:
        assert PING in stdout_of(MUTUAL, ["--warn-only", *RUN])

    def test_verbose_names_each_unit_as_it_starts(self, stdout_of: StdoutOf) -> None:
        assert "Parsing [1/1]: src/main.cpp\n" in stdout_of(MUTUAL, ["--verbose", *RUN])

    def test_verbose_names_each_unit_as_it_finishes(self, stdout_of: StdoutOf) -> None:
        assert "Parsed [1/1]: src/main.cpp in " in stdout_of(MUTUAL, ["--verbose", *RUN])

    @pytest.mark.usefixtures("quick_heartbeat")
    def test_verbose_names_a_unit_still_being_parsed(self, stdout_of: StdoutOf) -> None:
        printed = stdout_of(MUTUAL, ["--verbose", *RUN])
        assert "Still parsing [1/1]: src/main.cpp after " in printed

    def test_verbose_summarizes(self, stdout_of: StdoutOf) -> None:
        printed = stdout_of(MUTUAL, ["--verbose", *RUN])
        assert "Definitions checked: 3\nRoots: 1\nWarnings: 0\nFindings: 2\n" in printed

    def test_verbose_names_the_root_headers(self, stdout_of: StdoutOf) -> None:
        printed = stdout_of(ROOTS, ["--verbose", *DECLARED_RUN])
        assert "Roots declared in: include/api.h" in printed

    def test_verbose_names_the_exclusions(self, stdout_of: StdoutOf) -> None:
        printed = stdout_of(COMMANDS, ["--verbose", "--exclude", "b.cpp", *RUN])
        assert "Excluding patterns: b.cpp" in printed

    def test_a_path_outside_the_working_directory_prints_whole(
        self, write_tree: WriteTree, run_cli: RunCli, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = write_tree(MUTUAL)
        monkeypatch.chdir(root / "build")
        printed = run_cli(["--build-dir", ".", "--fail-fast", str(root / "src")])[1]
        whole = os.path.realpath(root / "src" / "main.cpp")
        assert printed == PING.replace("src/main.cpp", whole)


@pytest.mark.integration
class TestSelection:
    def test_exclude_leaves_out_a_source_file(self, stdout_of: StdoutOf) -> None:
        assert "unused_b" not in stdout_of(COMMANDS, ["--exclude", "b.cpp", *RUN])

    def test_exclude_matches_a_path(self, stdout_of: StdoutOf) -> None:
        assert "unused_b" not in stdout_of(COMMANDS, ["--exclude", "src/b.*", *RUN])

    def test_a_command_string_is_parsed(self, stdout_of: StdoutOf) -> None:
        assert "function unused_b" in stdout_of(COMMANDS, RUN)

    def test_a_header_roots_its_functions(self, stdout_of: StdoutOf) -> None:
        assert "api_" not in stdout_of(ROOTS, DECLARED_RUN)

    def test_a_header_roots_what_they_call(self, stdout_of: StdoutOf) -> None:
        assert "clamp" not in stdout_of(ROOTS, DECLARED_RUN)

    def test_a_named_root_is_alive(self, stdout_of: StdoutOf) -> None:
        assert "app::run" not in stdout_of(ROOTS, NAMED_RUN)

    def test_a_named_root_spares_no_other_function_of_its_name(
        self, stdout_of: StdoutOf
    ) -> None:
        assert "src/api.cpp:9:5: function run is reached" in stdout_of(ROOTS, NAMED_RUN)

    def test_verbose_names_the_libclang(self, stdout_of: StdoutOf, libclang: str) -> None:
        assert f"Libclang: {libclang}\n" in stdout_of(MUTUAL, ["--verbose", *RUN])

    def test_verbose_names_the_bindings_beside_it(
        self, stdout_of: StdoutOf, libclang: str
    ) -> None:
        assert f"Bindings: {find(libclang)}\n" in stdout_of(MUTUAL, ["--verbose", *RUN])


@pytest.mark.integration
class TestWideProgram:
    def test_counts_its_dead_definitions(self, stdout_of: StdoutOf) -> None:
        assert stdout_of(WIDE, ["--count", *WIDE_RUN]) == "13\n"

    def test_a_pool_finds_the_same(self, stdout_of: StdoutOf) -> None:
        assert stdout_of(WIDE, ["--count", *POOL_RUN]) == "13\n"

    def test_a_pool_prints_the_same_findings(
        self, write_tree: WriteTree, run_cli: RunCli
    ) -> None:
        write_tree(WIDE)
        assert run_cli(POOL_RUN)[1] == run_cli(WIDE_RUN)[1]

    def test_reports_an_unused_constant(self, stdout_of: StdoutOf) -> None:
        assert "src/main.cpp:66:17: variable corner" in stdout_of(WIDE, WIDE_RUN)

    def test_reports_an_unnamed_member_of_an_anonymous_union(self, stdout_of: StdoutOf) -> None:
        assert "src/shared.h:7:11: data member Counter::part" in stdout_of(WIDE, WIDE_RUN)

    def test_keeps_an_instantiated_data_member(self, stdout_of: StdoutOf) -> None:
        assert "Holder::held" not in stdout_of(WIDE, WIDE_RUN)

    def test_keeps_a_promise_named_through_an_alias(self, stdout_of: StdoutOf) -> None:
        assert "AliasPromise" not in stdout_of(WIDE, WIDE_RUN)

    def test_keeps_the_iterator_a_range_for_uses(self, stdout_of: StdoutOf) -> None:
        assert "Iter::" not in stdout_of(WIDE, WIDE_RUN)

    def test_verbose_warns_of_a_fallback_for_a_dependent_range(self, stderr_of: StderrOf) -> None:
        complained = stderr_of(WIDE, ["--verbose", *WIDE_RUN])
        assert f"Warning: falling back to {BEGIN_FALLBACK}\n" in complained


@pytest.mark.integration
class TestErrors:
    def test_a_root_naming_nothing_exits_two(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(CLEAN, ["--root", "nowhere", *RUN]) == EXIT_ERROR

    def test_a_root_naming_nothing_is_named(self, stderr_of: StderrOf) -> None:
        assert stderr_of(CLEAN, ["--root", "nowhere", *RUN]) == (
            "Error: --root nowhere names nothing\n"
        )

    def test_a_header_declaring_nothing_exits_two(self, exit_code_of: ExitCodeOf) -> None:
        args = ["--roots-declared-in", "include/empty.h", *RUN]
        assert exit_code_of(ROOTS, args) == EXIT_ERROR

    def test_a_parse_error_exits_two(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(BROKEN, RUN) == EXIT_ERROR

    def test_a_parse_error_is_named(self, stderr_of: StderrOf) -> None:
        assert stderr_of(BROKEN, RUN) == (
            "Error: src/main.cpp:1:21: use of undeclared identifier 'missing'\n"
        )

    def test_verbose_names_the_unit_that_failed(self, stdout_of: StdoutOf) -> None:
        assert "Failed [1/1]: src/main.cpp in " in stdout_of(BROKEN, ["--verbose", *RUN])

    def test_verbose_counts_the_errors(self, stdout_of: StdoutOf) -> None:
        assert "\nErrors: 1\n" in stdout_of(BROKEN, ["--verbose", *RUN])

    def test_verbose_names_a_parse_error_as_it_comes_and_at_the_end(
        self, stderr_of: StderrOf
    ) -> None:
        complained = stderr_of(BROKEN, ["--verbose", *RUN])
        assert complained.count("main.cpp:1:21: use of undeclared identifier 'missing'\n") == 2

    def test_a_missing_source_file_exits_two(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(MISSING_UNIT, RUN) == EXIT_ERROR

    def test_a_missing_build_directory_exits_two(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(CLEAN, ["--build-dir", "absent", "src"]) == EXIT_ERROR

    def test_a_missing_build_directory_is_named(self, stderr_of: StderrOf) -> None:
        assert "Cannot read absent/compile_commands.json" in stderr_of(
            CLEAN, ["--build-dir", "absent", "src"]
        )

    def test_an_unreadable_database_exits_two(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(UNREADABLE, RUN) == EXIT_ERROR

    def test_a_malformed_entry_exits_two(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(MALFORMED, RUN) == EXIT_ERROR

    def test_a_missing_tree_is_named(self, stderr_of: StderrOf) -> None:
        assert stderr_of(CLEAN, ["--build-dir", "build", "lib"]) == "Error: Path not found: lib\n"

    def test_sources_holding_no_unit_exit_two(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(ROOTS, ["--sources", "include", *RUN]) == EXIT_ERROR

    def test_a_file_that_is_no_libclang_exits_two(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(CLEAN, ["--libclang", "src/main.cpp", *RUN]) == EXIT_ERROR

    def test_zero_jobs_is_a_usage_error(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(CLEAN, ["--jobs", "0", *RUN]) == EXIT_ERROR

    def test_running_the_package_runs_the_cli(
        self, write_tree: WriteTree, libclang_flags: list[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        write_tree(MUTUAL)
        monkeypatch.delitem(sys.modules, "assert_cpp_definition_is_used.__main__", raising=False)
        argv = ["assert-cpp-definition-is-used", "--quiet", *libclang_flags, *RUN]
        monkeypatch.setattr(sys, "argv", argv)
        with pytest.raises(SystemExit, match=f"^{EXIT_FINDINGS}$"):
            runpy.run_module("assert_cpp_definition_is_used", run_name="__main__")
