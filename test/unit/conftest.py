from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

from assert_cpp_definition_is_used.scanner import Request, load, read_units, scan

if TYPE_CHECKING:
    from collections.abc import Callable
    from test.runners import WriteTree

    from assert_cpp_definition_is_used.scanner import Scan

    ScanOf = Callable[[dict[str, str], int, tuple[str, ...]], Scan]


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
