from __future__ import annotations

import ctypes
import os
import posixpath
from contextlib import nullcontext
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from test_doubles import (
    BUNDLED,
    WORK,
    FakeConfig,
    FakeIndex,
    FakeLibrary,
    FakePool,
    open_library,
    prototype,
)

from assert_cpp_definition_is_used import cli, scanner
from assert_cpp_definition_is_used.scanner import Scan, ScanError

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from test_doubles import FakeTranslationUnit
    from test_fixture_types import (
        DatabaseHolds,
        DatabaseLists,
        LibclangAnswers,
        Parses,
        ReadingRaises,
        ScanBreaks,
        ScanFinds,
    )

    from assert_cpp_definition_is_used.cli import Plan
    from assert_cpp_definition_is_used.scanner import Request, Unit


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

    def pool(**options: Any) -> FakePool:
        created.append(FakePool(**options))
        return created[-1]

    def scanned(units: Sequence[Unit], _request: Request) -> Scan:
        return Scan(errors=[unit.path for unit in units])

    monkeypatch.setattr(scanner, "ProcessPoolExecutor", pool)
    monkeypatch.setattr(scanner, "scan_units", scanned)
    return created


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

        def scanned(_units: Sequence[Unit], _request: Request, count: int) -> Scan:
            jobs.append(count)
            return result

        monkeypatch.setattr(cli, "prepare", lambda _args: plan)
        monkeypatch.setattr(cli, "scan", scanned)
        return jobs

    return finds


@pytest.fixture(name="scan_breaks")
def scan_breaks_fixture(monkeypatch: pytest.MonkeyPatch) -> ScanBreaks:
    def breaks(plan: Plan, message: str) -> None:
        def scanned(_units: Sequence[Unit], _request: Request, _jobs: int) -> Scan:
            raise ScanError(message)

        monkeypatch.setattr(cli, "prepare", lambda _args: plan)
        monkeypatch.setattr(cli, "scan", scanned)

    return breaks
