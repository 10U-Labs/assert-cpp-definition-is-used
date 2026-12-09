from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from assert_cpp_definition_is_used.bindings import find, use

if TYPE_CHECKING:
    from test_fixture_types import Install

HOMEBREW = "/opt/homebrew/opt/llvm/lib"
HOMEBREW_LIBRARY = f"{HOMEBREW}/libclang.dylib"
HOMEBREW_BINDINGS = f"{HOMEBREW}/python3.13/site-packages/clang"
DEBIAN_LIBRARY = "/usr/lib/llvm-23/lib/libclang-23.so.1"
DEBIAN_BINDINGS = "/usr/lib/python3/dist-packages/clang"
NEARER_BINDINGS = "/usr/lib/llvm-23/lib/python3/dist-packages/clang"
VENV = "/venv/lib/python3.13/site-packages"
VENV_BINDINGS = f"{VENV}/clang"
ODD = "/opt/llvm[23]/lib"


def _cindex(folder: str) -> str:
    return f"{folder}/cindex.py"


@pytest.mark.unit
class TestFind:
    def test_finds_the_bindings_beside_the_library(self, install: Install) -> None:
        install([_cindex(HOMEBREW_BINDINGS)])
        assert find(HOMEBREW_LIBRARY) == HOMEBREW_BINDINGS

    def test_finds_the_bindings_in_a_folder_above_the_library(self, install: Install) -> None:
        install([_cindex(DEBIAN_BINDINGS)])
        assert find(DEBIAN_LIBRARY) == DEBIAN_BINDINGS

    def test_finds_the_bindings_beside_the_file_a_link_names(self, install: Install) -> None:
        install([_cindex(HOMEBREW_BINDINGS)], links={"/work/libclang.dylib": HOMEBREW_LIBRARY})
        assert find("libclang.dylib") == HOMEBREW_BINDINGS

    def test_takes_the_nearest_bindings(self, install: Install) -> None:
        install([_cindex(DEBIAN_BINDINGS), _cindex(NEARER_BINDINGS)])
        assert find(DEBIAN_LIBRARY) == NEARER_BINDINGS

    def test_reads_a_folder_name_as_written(self, install: Install) -> None:
        install([_cindex(f"{ODD}/python3/site-packages/clang")])
        assert find(f"{ODD}/libclang.so") == f"{ODD}/python3/site-packages/clang"

    def test_prefers_the_bindings_beside_the_library_to_the_python_path(
        self, install: Install
    ) -> None:
        install([_cindex(DEBIAN_BINDINGS), _cindex(VENV_BINDINGS)], path=[VENV])
        assert find(DEBIAN_LIBRARY) == DEBIAN_BINDINGS

    def test_falls_back_on_the_bindings_on_the_python_path(self, install: Install) -> None:
        install([_cindex(VENV_BINDINGS)], path=[VENV])
        assert find(DEBIAN_LIBRARY) == VENV_BINDINGS

    def test_without_a_library_takes_the_bindings_on_the_python_path(
        self, install: Install
    ) -> None:
        install([_cindex(DEBIAN_BINDINGS), _cindex(VENV_BINDINGS)], path=[VENV])
        assert find(None) == VENV_BINDINGS

    def test_a_package_without_cindex_is_no_bindings(self, install: Install) -> None:
        install([f"{VENV_BINDINGS}/__init__.py"], path=[VENV])
        assert find(DEBIAN_LIBRARY) is None

    def test_finds_none_when_none_are_installed(self, install: Install) -> None:
        install([])
        assert find(DEBIAN_LIBRARY) is None


@pytest.mark.unit
class TestUse:
    def test_loads_cindex_from_the_folder(self, install: Install) -> None:
        install([])
        assert use(DEBIAN_BINDINGS).__file__ == _cindex(DEBIAN_BINDINGS)

    def test_runs_the_package_in_the_folder(self, install: Install) -> None:
        installed = install([])
        use(DEBIAN_BINDINGS)
        assert installed.executed == [f"{DEBIAN_BINDINGS}/__init__.py"]

    def test_makes_the_folder_the_path_of_the_package(self, install: Install) -> None:
        installed = install([])
        use(DEBIAN_BINDINGS)
        assert list(installed.modules["clang"].__path__) == [DEBIAN_BINDINGS]

    def test_keeps_the_bindings_already_loaded_from_the_folder(self, install: Install) -> None:
        install([])
        first = use(DEBIAN_BINDINGS)
        assert use(DEBIAN_BINDINGS) is first

    def test_replaces_bindings_loaded_from_another_folder(self, install: Install) -> None:
        install([])
        use(VENV_BINDINGS)
        assert use(DEBIAN_BINDINGS).__file__ == _cindex(DEBIAN_BINDINGS)
