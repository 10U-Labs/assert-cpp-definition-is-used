from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from test_doubles import BINDINGS, LIBCLANG
from test_saved import rewritten
from test_trees import CACHE, STRAY

from assert_cpp_definition_is_used import shards
from assert_cpp_definition_is_used.cache import Store, open_store
from assert_cpp_definition_is_used.facts import Graph, Scan
from assert_cpp_definition_is_used.scanner import Request, ScanError, Unit

if TYPE_CHECKING:
    from test_doubles import MemoryFiles

REQUEST = Request(LIBCLANG, BINDINGS, ("/work/src",), ("main",), (), ())
UNIT = Unit("/work/src/a.cpp", ("-std=c++20",))
OTHER = Unit("/work/src/b.cpp", ())
HEADER = "/work/src/a.h"
NOTES = f"{CACHE}/units/notes.txt"
NOT_A_SCAN = "[]"


def _ping() -> Scan:
    return Scan(graph=Graph(names={"ping": {"c:@F@ping"}}))


def _pong() -> Scan:
    return Scan(graph=Graph(names={"pong": {"c:@F@pong"}}))


def _opened(files: dict[str, str]) -> Store:
    files.setdefault(UNIT.path, "first")
    files.setdefault(OTHER.path, "second")
    return open_store(CACHE, REQUEST)


def _kept(files: dict[str, str], *parts: Scan) -> Store:
    store = _opened(files)
    store.keep(UNIT, [UNIT.path], [store.name(part) for part in parts])
    return store


def _both_kept(files: dict[str, str]) -> Store:
    store = _kept(files, _ping())
    store.keep(OTHER, [OTHER.path], [store.name(_pong())])
    return store


def _in(files: dict[str, str], folder: str) -> list[str]:
    return sorted(path for path in files if path.startswith(f"{CACHE}/{folder}/"))


def _spoiled(files: dict[str, str], folder: str, text: str) -> Store:
    for path in _in(files, folder):
        files[path] = text
    return open_store(CACHE, REQUEST)


def _changed(files: dict[str, str], folder: str, **fields: object) -> Store:
    for path in _in(files, folder):
        files[path] = rewritten(files[path], **fields)
    return open_store(CACHE, REQUEST)


def _identity() -> str:
    return open_store(CACHE, REQUEST).identity


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@pytest.mark.unit
class TestOpenStore:
    def test_makes_a_folder_for_units_and_one_for_parts(self, memory_disk: MemoryFiles) -> None:
        open_store(CACHE, REQUEST)
        assert memory_disk.folders == {f"{CACHE}/units", f"{CACHE}/parts"}

    @pytest.mark.usefixtures("memory_files")
    def test_a_folder_it_cannot_make_is_named(self) -> None:
        with pytest.raises(ScanError, match="^Cannot use absent as a cache: "):
            open_store("absent", REQUEST)

    @pytest.mark.usefixtures("memory_files")
    def test_the_same_tools_and_options_give_the_same_identity(self) -> None:
        assert _identity() == _identity()

    def test_another_libclang_gives_another_identity(self, memory_files: dict[str, str]) -> None:
        memory_files[LIBCLANG] = "one"
        first = _identity()
        memory_files[LIBCLANG] = "two"
        assert _identity() != first

    def test_other_bindings_give_another_identity(self, memory_files: dict[str, str]) -> None:
        first = _identity()
        memory_files[f"{BINDINGS}/cindex.py"] = "newer"
        assert _identity() != first

    @pytest.mark.usefixtures("memory_files")
    def test_other_roots_give_another_identity(self) -> None:
        other = replace(REQUEST, root_names=("app::run",))
        assert open_store(CACHE, other).identity != _identity()

    @pytest.mark.usefixtures("memory_files")
    def test_another_release_gives_another_identity(self, monkeypatch: pytest.MonkeyPatch) -> None:
        first = _identity()
        monkeypatch.setattr(shards, "version", lambda _name: "2.0")
        assert _identity() != first


@pytest.mark.unit
class TestDigest:
    def test_reads_each_file_once(self, memory_files: dict[str, str]) -> None:
        store = _opened(memory_files)
        first = store.digest(UNIT.path)
        memory_files[UNIT.path] = "changed"
        assert store.digest(UNIT.path) == first

    def test_a_file_it_cannot_read_has_none(self, memory_files: dict[str, str]) -> None:
        assert _opened(memory_files).digest(HEADER) is None


@pytest.mark.unit
class TestName:
    def test_the_same_part_gets_the_same_name(self, memory_files: dict[str, str]) -> None:
        store = _opened(memory_files)
        assert store.name(_ping()) == store.name(_ping())

    def test_two_parts_get_two_names(self, memory_files: dict[str, str]) -> None:
        store = _opened(memory_files)
        assert store.name(_ping()) != store.name(_pong())

    def test_writes_a_part_it_has_not_written(self, memory_files: dict[str, str]) -> None:
        name = _opened(memory_files).name(_ping())
        assert f"{CACHE}/parts/{name}.json" in memory_files

    def test_leaves_a_part_already_there(self, memory_files: dict[str, str]) -> None:
        store = _opened(memory_files)
        path = f"{CACHE}/parts/{store.name(_ping())}.json"
        memory_files[path] = "kept"
        store.name(_ping())
        assert memory_files[path] == "kept"

    @pytest.mark.usefixtures("memory_files")
    def test_a_part_it_cannot_write_is_named(self) -> None:
        with pytest.raises(ScanError, match="^Cannot write absent/parts/"):
            Store("absent", "id").name(_ping())


@pytest.mark.unit
class TestKeep:
    def test_records_what_each_file_it_read_held(self, memory_files: dict[str, str]) -> None:
        _kept(memory_files)
        entry = json.loads(memory_files[_in(memory_files, "units")[0]])
        assert entry["files"] == {UNIT.path: _sha("first")}

    def test_records_the_parts_it_named(self, memory_files: dict[str, str]) -> None:
        store = _kept(memory_files, _ping())
        entry = json.loads(memory_files[_in(memory_files, "units")[0]])
        assert entry["parts"] == [store.name(_ping())]

    @pytest.mark.usefixtures("memory_files")
    def test_an_entry_it_cannot_write_is_named(self) -> None:
        with pytest.raises(ScanError, match="^Cannot write absent/units/"):
            Store("absent", "id").keep(UNIT, [], [])


@pytest.mark.unit
class TestRecall:
    def test_a_unit_never_kept_is_not_recalled(self, memory_files: dict[str, str]) -> None:
        assert _opened(memory_files).recall(UNIT) is None

    def test_a_kept_unit_is_recalled_with_every_part(self, memory_files: dict[str, str]) -> None:
        _kept(memory_files, _ping(), _pong())
        found = open_store(CACHE, REQUEST).recall(UNIT)
        assert found is not None and set(found.graph.names) == {"ping", "pong"}

    def test_a_unit_whose_file_changed_is_not_recalled(self, memory_files: dict[str, str]) -> None:
        _kept(memory_files, _ping())
        memory_files[UNIT.path] = "changed"
        assert open_store(CACHE, REQUEST).recall(UNIT) is None

    def test_a_unit_whose_file_is_gone_is_not_recalled(self, memory_files: dict[str, str]) -> None:
        _kept(memory_files, _ping())
        del memory_files[UNIT.path]
        assert open_store(CACHE, REQUEST).recall(UNIT) is None

    def test_a_unit_kept_when_a_file_could_not_be_read_is_not_recalled(
        self, memory_files: dict[str, str]
    ) -> None:
        store = _opened(memory_files)
        store.keep(UNIT, [UNIT.path, HEADER], [store.name(_ping())])
        memory_files[HEADER] = "readable now"
        assert open_store(CACHE, REQUEST).recall(UNIT) is None

    def test_a_unit_with_another_command_is_not_recalled(
        self, memory_files: dict[str, str]
    ) -> None:
        _kept(memory_files, _ping())
        again = replace(UNIT, arguments=("-O2",))
        assert open_store(CACHE, REQUEST).recall(again) is None

    def test_an_entry_that_is_no_json_is_not_recalled(self, memory_files: dict[str, str]) -> None:
        _kept(memory_files, _ping())
        assert _spoiled(memory_files, "units", "{").recall(UNIT) is None

    def test_an_entry_naming_no_parts_is_not_recalled(self, memory_files: dict[str, str]) -> None:
        _kept(memory_files, _ping())
        assert _changed(memory_files, "units", parts=None).recall(UNIT) is None

    def test_an_entry_naming_no_files_is_not_recalled(self, memory_files: dict[str, str]) -> None:
        _kept(memory_files, _ping())
        assert _changed(memory_files, "units", files={}).recall(UNIT) is None

    def test_a_unit_whose_part_is_gone_is_not_recalled(self, memory_files: dict[str, str]) -> None:
        _kept(memory_files, _ping())
        del memory_files[_in(memory_files, "parts")[0]]
        assert open_store(CACHE, REQUEST).recall(UNIT) is None

    def test_a_part_that_does_not_match_its_name_is_not_recalled(
        self, memory_files: dict[str, str]
    ) -> None:
        _kept(memory_files, _ping())
        assert _changed(memory_files, "parts", names={}).recall(UNIT) is None

    def test_every_part_that_does_not_match_its_name_is_removed(
        self, memory_files: dict[str, str]
    ) -> None:
        _kept(memory_files, _ping(), _pong())
        _changed(memory_files, "parts", names={}).recall(UNIT)
        assert not _in(memory_files, "parts")

    def test_a_part_that_matches_its_name_but_holds_no_scan_is_not_recalled(
        self, memory_files: dict[str, str]
    ) -> None:
        memory_files[f"{CACHE}/parts/{_sha(NOT_A_SCAN)}.json"] = NOT_A_SCAN
        _opened(memory_files).keep(UNIT, [UNIT.path], [_sha(NOT_A_SCAN)])
        assert open_store(CACHE, REQUEST).recall(UNIT) is None

    def test_a_part_recalled_for_an_earlier_unit_is_not_merged_again(
        self, memory_files: dict[str, str]
    ) -> None:
        store = _kept(memory_files, _ping())
        store.keep(OTHER, [OTHER.path], [store.name(_ping())])
        later = open_store(CACHE, REQUEST)
        later.recall(UNIT)
        assert later.recall(OTHER) == Scan()

    def test_a_part_of_a_unit_not_recalled_is_merged_for_the_next(
        self, memory_files: dict[str, str]
    ) -> None:
        store = _kept(memory_files, _ping(), _pong())
        store.keep(OTHER, [OTHER.path], [store.name(_ping())])
        memory_files[f"{CACHE}/parts/{store.name(_pong())}.json"] = "{}"
        later = open_store(CACHE, REQUEST)
        later.recall(UNIT)
        assert later.recall(OTHER) == _ping()


@pytest.mark.unit
class TestPrune:
    def test_removes_the_entry_of_a_unit_the_run_left_out(
        self, memory_files: dict[str, str]
    ) -> None:
        _both_kept(memory_files).prune([UNIT])
        assert len(_in(memory_files, "units")) == 1

    def test_keeps_only_the_parts_its_units_name(self, memory_files: dict[str, str]) -> None:
        store = _both_kept(memory_files)
        store.prune([UNIT])
        assert _in(memory_files, "parts") == [f"{CACHE}/parts/{store.name(_ping())}.json"]

    def test_counts_what_it_removed(self, memory_files: dict[str, str]) -> None:
        assert _both_kept(memory_files).prune([UNIT]) == 2

    def test_removes_nothing_its_units_use(self, memory_files: dict[str, str]) -> None:
        assert _both_kept(memory_files).prune([UNIT, OTHER]) == 0

    def test_removes_a_file_named_as_it_names_its_own(self, memory_files: dict[str, str]) -> None:
        store = _kept(memory_files, _ping())
        memory_files[f"{CACHE}/units/{STRAY}"] = "stray"
        store.prune([UNIT])
        assert f"{CACHE}/units/{STRAY}" not in memory_files

    def test_leaves_a_file_it_did_not_write(self, memory_files: dict[str, str]) -> None:
        store = _kept(memory_files, _ping())
        memory_files[NOTES] = "notes"
        store.prune([UNIT])
        assert NOTES in memory_files

    @pytest.mark.usefixtures("memory_files")
    def test_a_folder_it_cannot_clear_is_named(self) -> None:
        with pytest.raises(ScanError, match="^Cannot clear absent: "):
            Store("absent", "id").prune([UNIT])
