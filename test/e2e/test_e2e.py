from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

import pytest
from test_trees import BROKEN, CLEAN, DEPENDENT, MUTUAL, POOL_RUN, RUN, WIDE

if TYPE_CHECKING:
    from test_fixture_types import ExitCodeOf, StderrOf, StdoutOf, WriteTree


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

    def test_the_console_script_is_installed(self, write_tree: WriteTree) -> None:
        write_tree(MUTUAL)
        result = subprocess.run(
            ["assert-cpp-definition-is-used", *RUN],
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
