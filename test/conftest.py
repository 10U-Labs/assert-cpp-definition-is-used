from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from test_read_sample import read_sample
from test_trees import CACHING, DATABASE

from assert_cpp_definition_is_used.cli import main

if TYPE_CHECKING:
    from test_fixture_types import (
        CachedAndFresh,
        ExitCodeOf,
        Filled,
        MergeAfter,
        Ran,
        RunCli,
        RunOver,
        SaveShards,
        StderrOf,
        StdoutOf,
        WholeAndSplit,
        WriteTree,
    )


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--libclang",
        default=None,
        help=(
            "The libclang the integration and end-to-end tests parse with, from an LLVM "
            "installed with its Python bindings."
        ),
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "unit: unit tests")
    config.addinivalue_line("markers", "integration: integration tests")
    config.addinivalue_line("markers", "e2e: end-to-end tests")


@pytest.fixture(name="libclang")
def libclang_fixture(request: pytest.FixtureRequest) -> str:
    chosen = request.config.getoption("libclang")
    if chosen is None:
        pytest.fail("name the libclang to parse with: pytest --libclang PATH")
    return str(chosen)


@pytest.fixture(name="libclang_flags")
def libclang_flags_fixture() -> list[str]:
    return []


@pytest.fixture(name="run_cli")
def run_cli_fixture(libclang_flags: list[str]) -> RunCli:
    def runner(args: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        exit_code = 0
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                main([*libclang_flags, *args])
            except SystemExit as exit_request:
                exit_code = int(exit_request.code) if exit_request.code is not None else 0
        return exit_code, stdout.getvalue(), stderr.getvalue()

    return runner


@pytest.fixture(name="write_tree")
def write_tree_fixture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> WriteTree:
    def builder(files: dict[str, str]) -> Path:
        written = {
            relative: read_sample(request.path.parent, name) for relative, name in files.items()
        }
        units = [
            {
                "directory": str(tmp_path),
                "file": relative,
                "arguments": [
                    "c++", "-std=c++20", "-Iinclude", "-c", relative, "-o", f"{relative}.o"
                ],
            }
            for relative in sorted(files)
            if relative.endswith(".cpp")
        ]
        written.setdefault(DATABASE, json.dumps(units, indent=2))
        for relative, content in written.items():
            path = tmp_path / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        monkeypatch.chdir(tmp_path)
        return tmp_path

    return builder


@pytest.fixture(name="run_over")
def run_over_fixture(write_tree: WriteTree, run_cli: RunCli) -> RunOver:
    def runner(files: dict[str, str], args: list[str]) -> tuple[int, str, str]:
        write_tree(files)
        return run_cli(args)

    return runner


@pytest.fixture(name="stdout_of")
def stdout_of_fixture(run_over: RunOver) -> StdoutOf:
    def printed(files: dict[str, str], args: list[str]) -> str:
        return run_over(files, args)[1]

    return printed


@pytest.fixture(name="stderr_of")
def stderr_of_fixture(run_over: RunOver) -> StderrOf:
    def complained(files: dict[str, str], args: list[str]) -> str:
        return run_over(files, args)[2]

    return complained


@pytest.fixture(name="exit_code_of")
def exit_code_of_fixture(run_over: RunOver) -> ExitCodeOf:
    def exited(files: dict[str, str], args: list[str]) -> int:
        return run_over(files, args)[0]

    return exited


@pytest.fixture(name="save_shards")
def save_shards_fixture(run_cli: RunCli) -> SaveShards:
    def saved(shards: dict[str, str], args: list[str]) -> list[str]:
        for path, part in shards.items():
            run_cli(["--shard", part, "--save", path, *args])
        return [*args, "--merge", *shards]

    return saved


@pytest.fixture(name="merge_after")
def merge_after_fixture(
    write_tree: WriteTree, run_cli: RunCli, save_shards: SaveShards
) -> MergeAfter:
    def merged(files: dict[str, str], shards: dict[str, str], args: list[str]) -> Ran:
        write_tree(files)
        return run_cli(save_shards(shards, args))

    return merged


@pytest.fixture(name="whole_and_split")
def whole_and_split_fixture(
    write_tree: WriteTree, run_cli: RunCli, save_shards: SaveShards
) -> WholeAndSplit:
    def both(files: dict[str, str], count: int, args: list[str]) -> tuple[Ran, Ran]:
        write_tree(files)
        shards = {f"shard-{index}.json": f"{index}/{count}" for index in range(1, count + 1)}
        return run_cli(args), run_cli(save_shards(shards, args))

    return both


@pytest.fixture(name="filled")
def filled_fixture(write_tree: WriteTree, run_cli: RunCli) -> Filled:
    def fill(files: dict[str, str], args: list[str]) -> Path:
        root = write_tree(files)
        run_cli([*CACHING, *args])
        return root

    return fill


@pytest.fixture(name="cached_and_fresh")
def cached_and_fresh_fixture(
    filled: Filled, run_cli: RunCli, request: pytest.FixtureRequest
) -> CachedAndFresh:
    def both(files: dict[str, str], changes: dict[str, str], args: list[str]) -> tuple[Ran, Ran]:
        root = filled(files, args)
        for relative, name in changes.items():
            content = read_sample(request.path.parent, name)
            (root / relative).write_text(content, encoding="utf-8")
        return run_cli([*CACHING, *args]), run_cli(args)

    return both
