from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

import pytest
from test_trees import (
    BROKEN,
    CLEAN,
    DEPENDENT,
    MUTUAL,
    POOL_RUN,
    RUN,
    STANDARD,
    SUGAR,
    VECTOR_LOOP,
    WIDE,
)

if TYPE_CHECKING:
    from test_fixture_types import (
        CachedAndFresh,
        ExitCodeOf,
        StderrOf,
        StdoutOf,
        WholeAndSplit,
        WriteTree,
    )

STANDARD_FINDINGS = "src/main.cpp:14:5: function unused is reached from no root\n"


@pytest.mark.e2e
class TestTheCommandAsAStep:
    def test_reports_both_halves_of_a_dead_cycle(self, stdout_of: StdoutOf) -> None:
        assert stdout_of(MUTUAL, RUN).count("is reached from no root") == 2

    def test_findings_fail_the_step(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(MUTUAL, RUN) == 1

    def test_a_clean_program_passes_the_step(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(CLEAN, RUN) == 0

    def test_a_parse_error_errors_the_step(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(BROKEN, RUN) == 2

    def test_a_parse_error_is_reported(self, stderr_of: StderrOf) -> None:
        assert "use of undeclared identifier 'missing'" in stderr_of(BROKEN, RUN)

    def test_a_dependent_name_keeps_its_target(self, stdout_of: StdoutOf) -> None:
        assert "Engine::start" not in stdout_of(DEPENDENT, RUN)

    def test_parallel_parsing_counts_the_wide_program(self, stdout_of: StdoutOf) -> None:
        assert stdout_of(WIDE, ["--count", *POOL_RUN]) == "13\n"

    def test_shards_merge_into_what_the_whole_run_reports(
        self, whole_and_split: WholeAndSplit
    ) -> None:
        whole, split = whole_and_split(WIDE, 2, POOL_RUN)
        assert split == whole

    def test_a_cached_pool_reports_what_a_fresh_one_does(
        self, cached_and_fresh: CachedAndFresh
    ) -> None:
        cached, fresh = cached_and_fresh(WIDE, {}, POOL_RUN)
        assert cached == fresh

    def test_a_cached_run_after_a_change_reports_what_a_fresh_one_does(
        self, cached_and_fresh: CachedAndFresh
    ) -> None:
        cached, fresh = cached_and_fresh(MUTUAL, {"src/main.cpp": "clean/main.cpp"}, RUN)
        assert cached == fresh

    def test_verbose_names_each_unit_a_pool_parses(self, stdout_of: StdoutOf) -> None:
        assert stdout_of(WIDE, ["--verbose", *POOL_RUN]).count("Parsed [") == 2

    def test_verbose_warns_of_a_fallback_a_pool_finds(self, stderr_of: StderrOf) -> None:
        complained = stderr_of(WIDE, ["--verbose", *POOL_RUN])
        assert "Warning: falling back to every entity named begin: src/main.cpp:117:3" in complained

    def test_a_sum_with_a_sizeof_passes_the_step(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(SUGAR, RUN) == 0

    def test_a_program_using_the_standard_library_is_checked(self, stdout_of: StdoutOf) -> None:
        assert stdout_of(STANDARD, RUN) == STANDARD_FINDINGS

    def test_a_loop_over_a_vector_redeclared_by_format_falls_back_nowhere(
        self, stderr_of: StderrOf
    ) -> None:
        assert not stderr_of(VECTOR_LOOP, ["--verbose", *RUN])

    def test_the_console_script_is_installed(
        self, write_tree: WriteTree, libclang_flags: list[str]
    ) -> None:
        write_tree(MUTUAL)
        result = subprocess.run(
            ["assert-cpp-definition-is-used", *libclang_flags, *RUN],
            capture_output=True,
            text=True,
            check=False,
        )
        assert "function pong is reached from no root" in result.stdout

    def test_help_names_the_program(self, stdout_of: StdoutOf) -> None:
        assert "assert-cpp-definition-is-used" in stdout_of({}, ["--help"])

    def test_no_arguments_is_a_usage_error(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of({}, []) == 2

    def test_a_missing_tree_exits_two(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of({}, ["--build-dir", "build", "no/such/tree"]) == 2
