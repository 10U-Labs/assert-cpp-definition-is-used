from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest
from clang.cindex import Cursor

from assert_cpp_definition_is_used import scanner
from assert_cpp_definition_is_used.scanner import Request, load, read_units, scan

if TYPE_CHECKING:
    from test_fixture_types import ScanOf, WriteTree

    from assert_cpp_definition_is_used.scanner import Scan


@pytest.fixture(name="scan_of")
def scan_of_fixture(write_tree: WriteTree) -> ScanOf:
    def scanned(files: dict[str, str], jobs: int, headers: tuple[str, ...]) -> Scan:
        root = write_tree(files)
        source = os.path.realpath(root / "src")
        request = Request(
            libclang=load(None),
            trees=(source,),
            root_names=("main", "app::run"),
            root_headers=tuple(os.path.realpath(root / header) for header in headers),
            exclude=(),
        )
        return scan(read_units("build", [source], []), request, jobs)

    return scanned


@pytest.fixture(name="newer_bindings")
def newer_bindings_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    original = Cursor.from_result

    def from_result(result: Cursor, argument: Cursor) -> Cursor | None:
        return original(result, None, (argument,))

    monkeypatch.setattr(Cursor, "from_result", staticmethod(from_result))


@pytest.fixture(name="unknown_bindings")
def unknown_bindings_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Cursor, "from_result", staticmethod(lambda result: result))


@pytest.fixture(name="quick_heartbeat")
def quick_heartbeat_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(scanner, "HEARTBEAT", 0.001)
