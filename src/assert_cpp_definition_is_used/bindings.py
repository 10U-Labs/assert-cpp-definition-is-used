from __future__ import annotations

import glob
import os
import sys
from importlib import import_module
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from importlib.machinery import ModuleSpec
    from types import ModuleType

PACKAGE = "clang"
MODULE = f"{PACKAGE}.cindex"
SITES = os.path.join("python3*", "*-packages")


def _ancestors(library: str) -> list[str]:
    folders: dict[str, None] = {}
    for start in (os.path.abspath(library), os.path.realpath(library)):
        folder = os.path.dirname(start)
        while folder not in folders:
            folders[folder] = None
            folder = os.path.dirname(folder)
    return list(folders)


def _places(libclang: str | None) -> list[str]:
    beside = (
        [os.path.join(glob.escape(folder), SITES) for folder in _ancestors(libclang)]
        if libclang
        else []
    )
    return [*beside, *(glob.escape(entry) for entry in sys.path)]


def find(libclang: str | None) -> str | None:
    for place in _places(libclang):
        found = sorted(glob.glob(os.path.join(place, PACKAGE, "cindex.py")))
        if found:
            return os.path.dirname(os.path.abspath(found[0]))
    return None


def _package(folder: str) -> None:
    path = os.path.join(folder, "__init__.py")
    loader = SourceFileLoader(PACKAGE, path)
    spec = spec_from_file_location(
        PACKAGE, path, loader=loader, submodule_search_locations=[folder]
    )
    package = module_from_spec(cast("ModuleSpec", spec))
    sys.modules[PACKAGE] = package
    loader.exec_module(package)


def use(folder: str) -> ModuleType:
    loaded = sys.modules.get(MODULE)
    if loaded is None or os.path.dirname(str(loaded.__file__)) != folder:
        sys.modules.pop(MODULE, None)
        _package(folder)
        loaded = import_module(MODULE)
    return loaded
