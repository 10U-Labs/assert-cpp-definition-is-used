from __future__ import annotations

import subprocess
import sys
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from test_fixture_types import RunCli


@pytest.fixture(name="chosen_libclang")
def chosen_libclang_fixture(request: pytest.FixtureRequest) -> list[str]:
    libclang = request.config.getoption("libclang")
    return [] if libclang is None else ["--libclang", str(libclang)]


@pytest.fixture(name="standard_headers")
def standard_headers_fixture(chosen_libclang: list[str]) -> None:
    if not chosen_libclang:
        pytest.skip("the bundled libclang carries no standard library headers")


@pytest.fixture(name="run_cli")
def run_cli_fixture(chosen_libclang: list[str]) -> RunCli:
    def runner(args: list[str]) -> tuple[int, str, str]:
        result = subprocess.run(
            [sys.executable, "-m", "assert_cpp_definition_is_used", *args, *chosen_libclang],
            capture_output=True,
            text=True,
            check=False,
        )
        return result.returncode, result.stdout, result.stderr

    return runner
