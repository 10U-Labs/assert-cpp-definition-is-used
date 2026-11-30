from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest
from test_trees import COMMANDS, MALFORMED, NOT_A_LIST, UNREADABLE

from assert_cpp_definition_is_used.scanner import ScanError, read_units

if TYPE_CHECKING:
    from test_fixture_types import WriteTree


@pytest.mark.integration
class TestReadUnits:
    def test_reads_every_listed_file_once(self, write_tree: WriteTree) -> None:
        root = write_tree(COMMANDS)
        units = read_units("build", [os.path.realpath(root / "src")], [])
        assert [os.path.basename(unit.path) for unit in units] == ["a.cpp", "b.cpp"]

    def test_keeps_the_first_entry_for_a_file(self, write_tree: WriteTree) -> None:
        root = write_tree(COMMANDS)
        units = read_units("build", [os.path.realpath(root / "src")], [])
        assert units[0].arguments == ("-std=c++20", "-working-directory=.", "-w")

    def test_splits_a_command_string(self, write_tree: WriteTree) -> None:
        root = write_tree(COMMANDS)
        units = read_units("build", [os.path.realpath(root / "src")], [])
        assert units[1].arguments[:2] == ("-std=c++20", "-Iinclude")

    def test_leaves_out_an_excluded_file(self, write_tree: WriteTree) -> None:
        root = write_tree(COMMANDS)
        units = read_units("build", [os.path.realpath(root / "src")], ["b.cpp"])
        assert len(units) == 1

    def test_leaves_out_a_file_outside_the_sources(self, write_tree: WriteTree) -> None:
        root = write_tree(COMMANDS)
        assert not read_units("build", [os.path.realpath(root / "test")], [])

    def test_a_missing_database_is_an_error(self, write_tree: WriteTree) -> None:
        root = write_tree(COMMANDS)
        with pytest.raises(ScanError, match="Cannot read"):
            read_units("nowhere", [os.path.realpath(root / "src")], [])

    def test_an_unparsable_database_is_an_error(self, write_tree: WriteTree) -> None:
        root = write_tree(UNREADABLE)
        with pytest.raises(ScanError, match="Cannot read"):
            read_units("build", [os.path.realpath(root / "src")], [])

    def test_an_entry_without_a_file_is_an_error(self, write_tree: WriteTree) -> None:
        root = write_tree(MALFORMED)
        with pytest.raises(ScanError, match="malformed entry"):
            read_units("build", [os.path.realpath(root / "src")], [])

    def test_a_database_that_is_not_a_list_is_an_error(self, write_tree: WriteTree) -> None:
        root = write_tree(NOT_A_LIST)
        with pytest.raises(ScanError, match="malformed entry"):
            read_units("build", [os.path.realpath(root)], [])
