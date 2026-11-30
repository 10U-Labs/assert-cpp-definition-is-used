from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from assert_cpp_definition_is_used.scanner import Scan

WriteTree = Callable[[dict[str, str]], Path]
RunCli = Callable[[list[str]], tuple[int, str, str]]
RunOver = Callable[[dict[str, str], list[str]], tuple[int, str, str]]
StdoutOf = Callable[[dict[str, str], list[str]], str]
StderrOf = Callable[[dict[str, str], list[str]], str]
ExitCodeOf = Callable[[dict[str, str], list[str]], int]
ScanOf = Callable[[dict[str, str], int, tuple[str, ...]], Scan]
