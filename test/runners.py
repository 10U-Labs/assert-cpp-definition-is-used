from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from pathlib import Path

    WriteTree = Callable[[dict[str, str]], Path]
    RunCli = Callable[[list[str]], tuple[int, str, str]]
    RunOver = Callable[[dict[str, str], list[str]], tuple[int, str, str]]
    StdoutOf = Callable[[dict[str, str], list[str]], str]
    StderrOf = Callable[[dict[str, str], list[str]], str]
    ExitCodeOf = Callable[[dict[str, str], list[str]], int]

DATABASE = "build/compile_commands.json"
FLAGS = ("-std=c++20", "-Iinclude")


def compile_commands(root: Path, files: Iterable[str]) -> str:
    entries = [
        {
            "directory": str(root),
            "file": name,
            "arguments": ["c++", *FLAGS, "-c", name, "-o", f"{name}.o"],
        }
        for name in sorted(files)
        if name.endswith(".cpp")
    ]
    return json.dumps(entries, indent=2)


def build_runner(write: WriteTree, run: RunCli) -> RunOver:
    def runner(files: dict[str, str], args: list[str]) -> tuple[int, str, str]:
        write(files)
        return run(args)

    return runner
