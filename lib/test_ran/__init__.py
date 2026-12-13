from __future__ import annotations

import io
from contextlib import redirect_stderr, redirect_stdout

from assert_cpp_definition_is_used.cli import main


def ran(argv: list[str]) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = 0
    with redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            main(argv)
        except SystemExit as exit_request:
            exit_code = int(exit_request.code) if exit_request.code is not None else 0
    return exit_code, stdout.getvalue(), stderr.getvalue()
