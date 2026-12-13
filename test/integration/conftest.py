from __future__ import annotations

import inspect
import os
from typing import TYPE_CHECKING, Any

import pytest
from test_ran import ran
from test_saved import relinked, rewritten
from test_trees import CACHE, CACHING, SHARD_FILE, TWO_SHARDS

from assert_cpp_definition_is_used import bindings, scanner
from assert_cpp_definition_is_used.scanner import Request, load, read_units, scan

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path
    from types import ModuleType

    from test_fixture_types import (
        Filled,
        MergeBare,
        MergeChanged,
        Ran,
        ReadOnly,
        RunCli,
        SaveShards,
        ScanOf,
        Spoiled,
        WriteTree,
    )

    from assert_cpp_definition_is_used.facts import Scan

FLAG_ENUM_KIND = 437
PREDEFINED_SUGAR_KIND = 182


@pytest.fixture(name="libclang_flags")
def libclang_flags_fixture(libclang: str) -> list[str]:
    return ["--libclang", libclang]


@pytest.fixture(name="cindex")
def cindex_fixture(libclang: str) -> ModuleType:
    return bindings.use(load(libclang)[1])


@pytest.fixture(name="not_a_library")
def not_a_library_fixture(tmp_path: Path) -> str:
    fake = tmp_path / "libclang.so"
    fake.write_text("not a library\n", encoding="utf-8")
    return str(fake)


@pytest.fixture(name="scan_of")
def scan_of_fixture(write_tree: WriteTree, libclang: str) -> ScanOf:
    def scanned(files: dict[str, str], jobs: int, headers: tuple[str, ...]) -> Scan:
        root = write_tree(files)
        source = os.path.realpath(root / "src")
        path, folder = load(libclang)
        request = Request(
            libclang=path,
            bindings=folder,
            trees=(source,),
            root_names=("main", "app::run"),
            root_headers=tuple(os.path.realpath(root / header) for header in headers),
            exclude=(),
        )
        return scan(read_units("build", [source], []), request, jobs)

    return scanned


@pytest.fixture(name="other_from_result")
def other_from_result_fixture(monkeypatch: pytest.MonkeyPatch, cindex: ModuleType) -> None:
    original: Callable[..., Any] = cindex.Cursor.from_result

    def three(result: object, argument: object, arguments: tuple[object] | None = None) -> Any:
        return original(result, argument if arguments is None else arguments[0])

    def two(result: object, argument: object) -> Any:
        return original(result, None, (argument,))

    takes_two = len(inspect.signature(original).parameters) == 2
    monkeypatch.setattr(cindex.Cursor, "from_result", staticmethod(three if takes_two else two))


@pytest.fixture(name="unknown_bindings")
def unknown_bindings_fixture(monkeypatch: pytest.MonkeyPatch, cindex: ModuleType) -> None:
    original: Callable[..., Any] = cindex.Cursor.from_result

    def unknown(result: object, argument: object, *, _form: object = None) -> Any:
        return original(result, argument)

    monkeypatch.setattr(cindex.Cursor, "from_result", staticmethod(unknown))


@pytest.fixture(name="bindings_without_new_kinds")
def bindings_without_new_kinds_fixture(
    monkeypatch: pytest.MonkeyPatch, cindex: ModuleType
) -> None:
    def unlisting(kinds: Any, unlisted: int) -> None:
        original: Callable[[int], Any] = kinds.from_id

        def from_id(value: int) -> Any:
            if value == unlisted:
                raise ValueError(f"Unknown template argument kind {value}")
            return original(value)

        monkeypatch.setattr(kinds, "from_id", from_id)

    unlisting(cindex.CursorKind, FLAG_ENUM_KIND)
    unlisting(cindex.TypeKind, PREDEFINED_SUGAR_KIND)


@pytest.fixture(name="quick_heartbeat")
def quick_heartbeat_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(scanner, "HEARTBEAT", 0.001)


@pytest.fixture(name="merge_changed")
def merge_changed_fixture(
    write_tree: WriteTree, run_cli: RunCli, save_shards: SaveShards
) -> MergeChanged:
    def merged(files: dict[str, str], changes: dict[str, object], args: list[str]) -> Ran:
        root = write_tree(files)
        merging = save_shards(TWO_SHARDS, args)
        first = root / next(iter(TWO_SHARDS))
        first.write_text(rewritten(first.read_text(encoding="utf-8"), **changes), encoding="utf-8")
        return run_cli(merging)

    return merged


@pytest.fixture(name="merge_bare")
def merge_bare_fixture(write_tree: WriteTree, save_shards: SaveShards) -> MergeBare:
    def merged(files: dict[str, str], libclang: str | None, args: list[str]) -> Ran:
        shard = write_tree(files) / SHARD_FILE
        merging = save_shards(TWO_SHARDS, args)
        if libclang is not None:
            text = relinked(shard.read_text(encoding="utf-8"), libclang)
            shard.write_text(text, encoding="utf-8")
        return ran(merging)

    return merged


@pytest.fixture(name="spoiled")
def spoiled_fixture(filled: Filled, run_cli: RunCli) -> Spoiled:
    def both(
        files: dict[str, str], folder: str, changes: dict[str, object], args: list[str]
    ) -> tuple[Ran, Ran]:
        root = filled(files, args)
        for kept in (root / CACHE / folder).iterdir():
            changed = rewritten(kept.read_text(encoding="utf-8"), **changes)
            kept.write_text(changed, encoding="utf-8")
        return run_cli([*CACHING, *args]), run_cli(args)

    return both


@pytest.fixture(name="read_only")
def read_only_fixture() -> Iterator[ReadOnly]:
    locked: list[Path] = []

    def lock(folder: Path) -> None:
        folder.chmod(0o555)
        locked.append(folder)

    yield lock
    for folder in locked:
        folder.chmod(0o755)
