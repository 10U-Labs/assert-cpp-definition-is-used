from __future__ import annotations

import subprocess
import sys
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from test_fixture_types import RunCli


@pytest.fixture(name="libclang_flags")
def libclang_flags_fixture(libclang: str) -> list[str]:
    return ["--libclang", libclang]


@pytest.fixture(name="run_cli")
def run_cli_fixture(libclang_flags: list[str]) -> RunCli:
    def runner(args: list[str]) -> tuple[int, str, str]:
        result = subprocess.run(
            [sys.executable, "-m", "assert_cpp_definition_is_used", *libclang_flags, *args],
            capture_output=True,
            text=True,
            check=False,
        )
        return result.returncode, result.stdout, result.stderr

    return runner
