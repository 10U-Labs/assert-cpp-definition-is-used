from __future__ import annotations

import ctypes
import glob
import os
import posixpath
from concurrent.futures import wait
from contextlib import nullcontext
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from test_doubles import (
    BINDINGS,
    LIBCLANG,
    RELEASE,
    WORK,
    FakeIndex,
    FakeLibrary,
    FakePool,
    Installed,
    MemoryFiles,
    fake_cindex,
    open_library,
    prototype,
)
from test_trees import SHARD_RUN

from assert_cpp_definition_is_used import bindings, cache, cli, scanner, shards
from assert_cpp_definition_is_used.cli import Plan
from assert_cpp_definition_is_used.facts import Scan
from assert_cpp_definition_is_used.scanner import Outcome, Request, ScanError, Unit

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence
    from concurrent.futures import Future
    from types import ModuleType

    from test_doubles import FakeConfig, FakeTranslationUnit
    from test_fixture_types import (
        BindingsAt,
        DatabaseHolds,
        DatabaseLists,
        Install,
        LibclangAnswers,
        Parses,
        ReadingRaises,
        Ran,
        RunCli,
        ScanBreaks,
        ScanFinds,
        ShardRun,
    )

    from assert_cpp_definition_is_used.cache import Store
    from assert_cpp_definition_is_used.scanner import Progress


@pytest.fixture(name="virtual_filesystem", autouse=True)
def virtual_filesystem_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    path = SimpleNamespace(
        abspath=lambda name: posixpath.normpath(posixpath.join(WORK, name)),
        basename=posixpath.basename,
        dirname=posixpath.dirname,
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
    monkeypatch.setattr(bindings, "os", system)


@pytest.fixture(name="fixed_release", autouse=True)
def fixed_release_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shards, "version", lambda _name: RELEASE)


@pytest.fixture(name="memory_disk")
def memory_disk_fixture(monkeypatch: pytest.MonkeyPatch) -> MemoryFiles:
    memory = MemoryFiles()
    path = SimpleNamespace(basename=posixpath.basename, exists=memory.exists, join=posixpath.join)
    system = SimpleNamespace(
        listdir=memory.listdir, makedirs=memory.makedirs, path=path, remove=memory.remove
    )
    for module in (scanner, shards, cache):
        monkeypatch.setattr(module, "open", memory.open_file, raising=False)
    monkeypatch.setattr(cache, "os", system)
    return memory


@pytest.fixture(name="memory_files")
def memory_files_fixture(memory_disk: MemoryFiles) -> dict[str, str]:
    return memory_disk.files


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


@pytest.fixture(name="install")
def install_fixture(monkeypatch: pytest.MonkeyPatch) -> Install:
    def installs(
        files: Iterable[str], links: Mapping[str, str] | None = None, path: Sequence[str] = ()
    ) -> Installed:
        installed = Installed(set(files), dict(links or {}), list(path))
        found = SimpleNamespace(glob=installed.glob, escape=glob.escape)
        system = SimpleNamespace(modules=installed.modules, path=installed.path)
        monkeypatch.setattr(bindings, "glob", found)
        monkeypatch.setattr(bindings, "sys", system)
        monkeypatch.setattr(bindings.os.path, "realpath", installed.realpath)
        monkeypatch.setattr(bindings, "SourceFileLoader", installed.loader)
        monkeypatch.setattr(bindings, "spec_from_file_location", installed.spec)
        monkeypatch.setattr(bindings, "module_from_spec", installed.module)
        monkeypatch.setattr(bindings, "import_module", installed.import_module)
        return installed

    return installs


@pytest.fixture(name="bindings_at")
def bindings_at_fixture(monkeypatch: pytest.MonkeyPatch) -> BindingsAt:
    def found(folder: str | None) -> type[FakeConfig]:
        cindex = fake_cindex()
        finder = SimpleNamespace(find=lambda _requested: folder, use=lambda _folder: cindex)
        monkeypatch.setattr(scanner, "bindings", finder)
        monkeypatch.setattr(scanner, "Library", open_library)
        config: type[FakeConfig] = vars(cindex)["Config"]
        return config

    return found


@pytest.fixture(name="libclang_answers")
def libclang_answers_fixture(monkeypatch: pytest.MonkeyPatch) -> LibclangAnswers:
    def answers(template: object, binary: int, unary: int) -> ModuleType:
        functions = {
            "clang_getSpecializedCursorTemplate": lambda _cursor: template,
            "clang_getCursorBinaryOperatorKind": lambda _cursor: binary,
            "clang_getCursorUnaryOperatorKind": lambda _cursor: unary,
        }
        library = SimpleNamespace(
            CDLL=lambda _path: functions, CFUNCTYPE=prototype, c_int=ctypes.c_int
        )
        monkeypatch.setattr(scanner, "ctypes", library)
        return fake_cindex()

    return answers


@pytest.fixture(name="libclang_answers_to_newer_bindings")
def libclang_answers_to_newer_bindings_fixture(
    libclang_answers: LibclangAnswers,
) -> LibclangAnswers:
    def answers(template: object, binary: int, unary: int) -> ModuleType:
        cindex = libclang_answers(template, binary, unary)
        vars(cindex).update(Cursor=SimpleNamespace(from_result=lambda result, _argument: result))
        return cindex

    return answers


@pytest.fixture(name="parses")
def parses_fixture(monkeypatch: pytest.MonkeyPatch) -> Parses:
    def parses(parsed: Mapping[str, FakeTranslationUnit | Exception]) -> None:
        cindex = fake_cindex(Index=SimpleNamespace(create=lambda: FakeIndex(parsed)))
        monkeypatch.setattr(scanner, "bindings", SimpleNamespace(use=lambda _folder: cindex))
        monkeypatch.setattr(scanner, "Library", lambda _path, _cindex: FakeLibrary())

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
    monkeypatch.setattr(scanner, "start_worker", lambda _request, _store: None)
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
        monkeypatch.setattr(cli, "load", lambda requested: (requested or LIBCLANG, BINDINGS))
        return reads

    return lists


@pytest.fixture(name="scan_finds")
def scan_finds_fixture(monkeypatch: pytest.MonkeyPatch) -> ScanFinds:
    def finds(plan: Plan, result: Scan) -> list[tuple[int, Store | None]]:
        calls: list[tuple[int, Store | None]] = []

        def scanned(
            units: Sequence[Unit],
            _request: Request,
            count: int,
            progress: Progress,
            store: Store | None,
        ) -> Scan:
            calls.append((count, store))
            for number, unit in enumerate(units, 1):
                progress.started(number, unit)
                progress.finished(number, unit, Outcome(result, 1.0))
            return result

        monkeypatch.setattr(cli, "prepare", lambda _args: plan)
        monkeypatch.setattr(cli, "scan", scanned)
        return calls

    return finds


@pytest.fixture(name="scan_breaks")
def scan_breaks_fixture(monkeypatch: pytest.MonkeyPatch) -> ScanBreaks:
    def breaks(plan: Plan, message: str) -> None:
        def scanned(*_arguments: object) -> Scan:
            raise ScanError(message)

        monkeypatch.setattr(cli, "prepare", lambda _args: plan)
        monkeypatch.setattr(cli, "scan", scanned)

    return breaks


@pytest.fixture(name="shard_run")
def shard_run_fixture(scan_finds: ScanFinds, run_cli: RunCli) -> ShardRun:
    def runs(result: Scan, *flags: str) -> Ran:
        request = Request(
            libclang=LIBCLANG,
            bindings=BINDINGS,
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
