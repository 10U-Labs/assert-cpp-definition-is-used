from __future__ import annotations

import argparse
import os
from typing import TYPE_CHECKING

import pytest
from test_trees import COMMANDS

from assert_cpp_definition_is_used.bindings import find
from assert_cpp_definition_is_used.cli import create_parser, existing, prepare
from assert_cpp_definition_is_used.scanner import ScanError

if TYPE_CHECKING:
    from pathlib import Path

    from test_fixture_types import WriteTree


def _args(libclang: str, *argv: str) -> argparse.Namespace:
    return create_parser().parse_args(["--build-dir", "build", "--libclang", libclang, *argv])


@pytest.mark.integration
class TestPrepare:
    def test_existing_refuses_a_missing_path(self, tmp_path: Path) -> None:
        with pytest.raises(ScanError, match="Path not found"):
            existing([str(tmp_path / "absent")])

    def test_existing_resolves_a_path(self, tmp_path: Path) -> None:
        assert existing([str(tmp_path)]) == [os.path.realpath(tmp_path)]

    def test_lists_the_units(self, write_tree: WriteTree, libclang: str) -> None:
        write_tree(COMMANDS)
        assert len(prepare(_args(libclang, "src")).units) == 2

    def test_carries_the_roots(self, write_tree: WriteTree, libclang: str) -> None:
        write_tree(COMMANDS)
        plan = prepare(_args(libclang, "--root", "::a::b", "src"))
        assert plan.request.root_names == ("a::b",)

    def test_resolves_the_root_headers(self, write_tree: WriteTree, libclang: str) -> None:
        root = write_tree(COMMANDS)
        plan = prepare(_args(libclang, "--roots-declared-in", "src/a.cpp", "src"))
        assert plan.request.root_headers == (os.path.realpath(root / "src" / "a.cpp"),)

    def test_carries_the_exclusions(self, write_tree: WriteTree, libclang: str) -> None:
        write_tree(COMMANDS)
        plan = prepare(_args(libclang, "--exclude", "b.cpp", "src"))
        assert plan.request.exclude == ("b.cpp",)

    def test_carries_the_bindings_beside_the_libclang(
        self, write_tree: WriteTree, libclang: str
    ) -> None:
        write_tree(COMMANDS)
        assert prepare(_args(libclang, "src")).request.bindings == find(libclang)

    def test_refuses_sources_with_no_unit(self, write_tree: WriteTree, libclang: str) -> None:
        write_tree(COMMANDS)
        with pytest.raises(ScanError, match="lists no translation unit"):
            prepare(_args(libclang, "--sources", "build", "src"))
