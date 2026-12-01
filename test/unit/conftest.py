from __future__ import annotations

import ctypes
import os
import posixpath
from concurrent.futures import wait
from contextlib import nullcontext
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from test_doubles import (
    BUNDLED,
    RELEASE,
    WORK,
    FakeConfig,
    FakeIndex,
    FakeLibrary,
    FakePool,
    MemoryFiles,
    open_library,
    prototype,
)
from test_trees import SHARD_RUN

from assert_cpp_definition_is_used import cli, scanner, shards
from assert_cpp_definition_is_used.cli import Plan
from assert_cpp_definition_is_used.scanner import Outcome, Request, Scan, ScanError, Unit

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence
    from concurrent.futures import Future

    from test_doubles import FakeTranslationUnit
    from test_fixture_types import (
        DatabaseHolds,
        DatabaseLists,
        LibclangAnswers,
        Parses,
        ReadingRaises,
        Ran,
        RunCli,
        ScanBreaks,
        ScanFinds,
        ShardRun,
    )

    from assert_cpp_definition_is_used.scanner import Progress


@pytest.fixture(name="virtual_filesystem", autouse=True)
def virtual_filesystem_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    path = SimpleNamespace(
        basename=posixpath.basename,
        exists=lambda name: "absent" not in name,
        join=posixpath.join,
        realpath=lambda name: posixpath.normpath(posixpath.join(WORK, name)),
        relpath=posixpath.relpath,
    )
    system = SimpleNamespace(
        cpu_count=os.cpu_count,
        getcwd=lambda: WORK,
        pardir=posixpath.pardir,
        path=path,
        sep=posixpath.sep,
    )
    monkeypatch.setattr(scanner, "os", system)
    monkeypatch.setattr(cli, "os", system)


@pytest.fixture(name="fixed_release", autouse=True)
def fixed_release_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shards, "version", lambda _name: RELEASE)


@pytest.fixture(name="memory_files")
def memory_files_fixture(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    memory = MemoryFiles()
    monkeypatch.setattr(scanner, "open", memory.open_file, raising=False)
    monkeypatch.setattr(shards, "open", memory.open_file, raising=False)
    return memory.files


@pytest.fixture(name="source_ranges")
def source_ranges_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    ranges = SimpleNamespace(from_locations=lambda start, end: (start, end))
    monkeypatch.setattr(scanner, "SourceRange", ranges)


@pytest.fixture(name="database_holds")
def database_holds_fixture(monkeypatch: pytest.MonkeyPatch) -> DatabaseHolds:
    def holds(entries: object) -> None:
        def opened(*_args: object, **_kwargs: object) -> nullcontext[None]:
            return nullcontext()

        monkeypatch.setattr(scanner, "open", opened, raising=False)
        monkeypatch.setattr(scanner, "json", SimpleNamespace(load=lambda _handle: entries))

    return holds


@pytest.fixture(name="reading_raises")
def reading_raises_fixture(monkeypatch: pytest.MonkeyPatch) -> ReadingRaises:
    def raises(error: Exception) -> None:
        def refuse(*_args: object, **_kwargs: object) -> None:
            raise error

        monkeypatch.setattr(scanner, "open", refuse, raising=False)

    return raises


@pytest.fixture(name="bundled_libclang")
def bundled_libclang_fixture(monkeypatch: pytest.MonkeyPatch) -> type[FakeConfig]:
    monkeypatch.setattr(FakeConfig, "library_file", None)
    monkeypatch.setattr(FakeConfig, "compatibility_check", True)
    monkeypatch.setattr(scanner, "Config", FakeConfig)
    monkeypatch.setattr(scanner, "Library", open_library)
    return FakeConfig


@pytest.fixture(name="libclang_answers")
def libclang_answers_fixture(monkeypatch: pytest.MonkeyPatch) -> LibclangAnswers:
    def answers(template: object, binary: int, unary: int) -> None:
        functions = {
            "clang_getSpecializedCursorTemplate": lambda _cursor: template,
            "clang_getCursorBinaryOperatorKind": lambda _cursor: binary,
            "clang_getCursorUnaryOperatorKind": lambda _cursor: unary,
        }
        library = SimpleNamespace(
            CDLL=lambda _path: functions, CFUNCTYPE=prototype, c_int=ctypes.c_int
        )
        cursors = SimpleNamespace(from_result=lambda result, _function, _arguments: result)
        monkeypatch.setattr(scanner, "ctypes", library)
        monkeypatch.setattr(scanner, "Cursor", cursors)

    return answers


@pytest.fixture(name="libclang_answers_to_newer_bindings")
def libclang_answers_to_newer_bindings_fixture(
    monkeypatch: pytest.MonkeyPatch, libclang_answers: LibclangAnswers
) -> LibclangAnswers:
    def answers(template: object, binary: int, unary: int) -> None:
        libclang_answers(template, binary, unary)
        cursors = SimpleNamespace(from_result=lambda result, _argument: result)
        monkeypatch.setattr(scanner, "Cursor", cursors)

    return answers


@pytest.fixture(name="parses")
def parses_fixture(monkeypatch: pytest.MonkeyPatch) -> Parses:
    def parses(parsed: Mapping[str, FakeTranslationUnit | Exception]) -> None:
        index = SimpleNamespace(create=lambda: FakeIndex(parsed))
        monkeypatch.setattr(scanner, "load", lambda requested: requested)
        monkeypatch.setattr(scanner, "Library", lambda _path: FakeLibrary())
        monkeypatch.setattr(scanner, "Index", index)

    return parses


@pytest.fixture(name="pools")
def pools_fixture(monkeypatch: pytest.MonkeyPatch) -> list[FakePool]:
    created: list[FakePool] = []

    def opener(kind: str) -> Callable[..., FakePool]:
        def pool(**options: Any) -> FakePool:
            created.append(FakePool(kind, **options))
            return created[-1]

        return pool

    def scanned(unit: Unit) -> Outcome:
        if "broken" in unit.path:
            raise ScanError(f"{unit.path}: cannot walk")
        return Outcome(Scan(errors=[unit.path]))

    monkeypatch.setattr(scanner, "ProcessPoolExecutor", opener("process"))
    monkeypatch.setattr(scanner, "ThreadPoolExecutor", opener("thread"))
    monkeypatch.setattr(scanner, "start_worker", lambda _request: None)
    monkeypatch.setattr(scanner, "scan_in_worker", scanned)
    return created


@pytest.fixture(name="stalls")
def stalls_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    stalled_once: list[bool] = []

    def stalled(futures: Iterable[Future[Outcome]], **options: Any) -> tuple[set[Any], set[Any]]:
        if not stalled_once:
            stalled_once.append(True)
            return set(), set(futures)
        return wait(futures, **options)

    monkeypatch.setattr(scanner, "wait", stalled)


@pytest.fixture(name="database_lists")
def database_lists_fixture(monkeypatch: pytest.MonkeyPatch) -> DatabaseLists:
    def lists(units: list[Unit]) -> list[tuple[str, list[str], list[str]]]:
        reads: list[tuple[str, list[str], list[str]]] = []

        def read(build_dir: str, sources: Sequence[str], exclude: Sequence[str]) -> list[Unit]:
            reads.append((build_dir, list(sources), list(exclude)))
            return list(units)

        monkeypatch.setattr(cli, "read_units", read)
        monkeypatch.setattr(cli, "load", lambda requested: requested or BUNDLED)
        return reads

    return lists


@pytest.fixture(name="scan_finds")
def scan_finds_fixture(monkeypatch: pytest.MonkeyPatch) -> ScanFinds:
    def finds(plan: Plan, result: Scan) -> list[int]:
        jobs: list[int] = []

        def scanned(
            units: Sequence[Unit], _request: Request, count: int, progress: Progress
        ) -> Scan:
            jobs.append(count)
            for number, unit in enumerate(units, 1):
                progress.started(number, unit)
                progress.finished(number, unit, Outcome(result, 1.0))
            return result

        monkeypatch.setattr(cli, "prepare", lambda _args: plan)
        monkeypatch.setattr(cli, "scan", scanned)
        return jobs

    return finds


@pytest.fixture(name="scan_breaks")
def scan_breaks_fixture(monkeypatch: pytest.MonkeyPatch) -> ScanBreaks:
    def breaks(plan: Plan, message: str) -> None:
        def scanned(
            _units: Sequence[Unit], _request: Request, _jobs: int, _progress: Progress
        ) -> Scan:
            raise ScanError(message)

        monkeypatch.setattr(cli, "prepare", lambda _args: plan)
        monkeypatch.setattr(cli, "scan", scanned)

    return breaks


@pytest.fixture(name="shard_run")
def shard_run_fixture(scan_finds: ScanFinds, run_cli: RunCli) -> ShardRun:
    def runs(result: Scan, *flags: str) -> Ran:
        request = Request(
            libclang=BUNDLED,
            trees=(f"{WORK}/src",),
            root_names=("main",),
            root_headers=(),
            exclude=(),
        )
        listed = [Unit(path=f"{WORK}/src/{name}", arguments=()) for name in ("a.cpp", "b.cpp")]
        plan = Plan(listed[:1], request, "build/compile_commands.json", listed, (1, 2))
        scan_finds(plan, result)
        return run_cli([*flags, *SHARD_RUN])

    return runs
