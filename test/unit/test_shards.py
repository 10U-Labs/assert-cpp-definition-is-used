from __future__ import annotations

import json
from dataclasses import replace

import pytest
from test_doubles import RELEASE
from test_saved import rewritten

from assert_cpp_definition_is_used.facts import Definition, Graph, Roots, Scan, Site
from assert_cpp_definition_is_used.scanner import ScanError
from assert_cpp_definition_is_used.shards import (
    Saved,
    combine,
    disagreements,
    read_saved,
    save,
)

PATH = "a.json"
PING = Definition(path="/work/src/a.cpp", line=3, column=6, kind="function", name="ping")
PONG = replace(PING, line=9, name="pong")
OPTIONS = {"trees": ["/work/src"], "--root": ["main"]}
LINKED = {**OPTIONS, "--libclang": ["/opt/llvm/lib/libclang.so"]}
FOUND = Scan(
    definitions={"c:@F@ping": PING},
    graph=Graph(
        edges={"c:@F@main": {"c:@F@ping", "c:@F@pong"}},
        fallbacks={"c:@F@main": {"start"}},
        names={"start": {"c:@F@start"}},
    ),
    roots=Roots(
        initialized={"c:@registrar"},
        named={"main": {"c:@F@main"}},
        declared={"/work/include/api.h": {"c:@F@api"}},
    ),
    sites={Site("/work/src/a.cpp", 4, 2, "start"), Site("/work/src/a.cpp", 1, 1, "begin")},
)
WHOLE = Saved(PATH, (1, 1), ("/work/src/a.cpp",), OPTIONS, FOUND)
FIRST = replace(WHOLE, shard=(1, 2))
SECOND = replace(WHOLE, path="b.json", shard=(2, 2))


def _saved_then(files: dict[str, str], **changes: object) -> Saved:
    save(WHOLE)
    files[PATH] = rewritten(files[PATH], **changes)
    return read_saved(PATH)


@pytest.mark.unit
@pytest.mark.usefixtures("memory_files")
class TestSave:
    def test_a_saved_scan_reads_back_whole(self) -> None:
        save(WHOLE)
        assert read_saved(PATH) == WHOLE

    def test_a_scan_is_saved_with_the_release_that_made_it(
        self, memory_files: dict[str, str]
    ) -> None:
        save(WHOLE)
        assert json.loads(memory_files[PATH])["version"] == RELEASE

    def test_a_scan_that_cannot_be_written_is_named(self) -> None:
        with pytest.raises(ScanError, match="^Cannot write absent/a.json: "):
            save(replace(WHOLE, path="absent/a.json"))


@pytest.mark.unit
@pytest.mark.usefixtures("memory_files")
class TestReadSaved:
    def test_a_missing_file_cannot_be_read(self) -> None:
        with pytest.raises(ScanError, match="^Cannot read absent.json: "):
            read_saved("absent.json")

    def test_a_file_of_no_json_cannot_be_read(self, memory_files: dict[str, str]) -> None:
        memory_files[PATH] = "{"
        with pytest.raises(ScanError, match="^Cannot read a.json: "):
            read_saved(PATH)

    def test_a_file_of_another_kind_holds_no_scan(self, memory_files: dict[str, str]) -> None:
        memory_files[PATH] = "[]"
        with pytest.raises(ScanError, match="^a.json holds no scan saved by --save$"):
            read_saved(PATH)

    def test_a_scan_of_another_release_is_refused(self, memory_files: dict[str, str]) -> None:
        with pytest.raises(ScanError, match=f"^a.json was saved by version 0.9, not {RELEASE}$"):
            _saved_then(memory_files, version="0.9")

    def test_a_scan_missing_a_part_is_malformed(self, memory_files: dict[str, str]) -> None:
        with pytest.raises(ScanError, match="^a.json holds a malformed scan: "):
            _saved_then(memory_files, scan=None)

    def test_a_shard_that_is_no_pair_is_malformed(self, memory_files: dict[str, str]) -> None:
        with pytest.raises(ScanError, match="^a.json holds a malformed scan: "):
            _saved_then(memory_files, shard=[1])


@pytest.mark.unit
class TestDisagreements:
    def test_shards_that_agree_disagree_on_nothing(self) -> None:
        assert not disagreements([SECOND, FIRST], OPTIONS)

    def test_names_an_option_a_shard_was_saved_with(self) -> None:
        other = replace(WHOLE, options={**OPTIONS, "--root": ["app::run", "main"]})
        assert disagreements([other], OPTIONS) == [
            "a.json was saved with --root app::run, main, not main"
        ]

    def test_names_an_option_a_shard_was_saved_without(self) -> None:
        other = replace(WHOLE, options={"trees": ["/work/src"]})
        assert disagreements([other], OPTIONS) == ["a.json was saved with --root none, not main"]

    def test_shards_that_agree_on_an_option_not_given_disagree_on_nothing(self) -> None:
        linked = [replace(one, options=LINKED) for one in (FIRST, SECOND)]
        assert not disagreements(linked, OPTIONS)

    def test_names_an_option_not_given_that_the_shards_differ_on(self) -> None:
        first = replace(FIRST, options=LINKED)
        assert disagreements([first, SECOND], OPTIONS) == [
            "the saved scans were saved with different --libclang: "
            "a.json: /opt/llvm/lib/libclang.so; b.json: none"
        ]

    def test_names_shards_that_split_different_units(self) -> None:
        other = replace(SECOND, units=("/work/src/b.cpp",))
        assert disagreements([FIRST, other], OPTIONS) == [
            "the saved scans split different lists of translation units"
        ]

    def test_names_shards_of_different_counts(self) -> None:
        other = replace(SECOND, shard=(1, 3))
        assert disagreements([FIRST, other], OPTIONS) == [
            "the saved scans are shards of different counts: 2, 3"
        ]

    def test_names_a_missing_shard(self) -> None:
        assert disagreements([FIRST], OPTIONS) == ["no saved scan is shard 2/2"]

    def test_names_a_shard_saved_twice(self) -> None:
        again = replace(WHOLE, path="b.json")
        assert disagreements([WHOLE, again], OPTIONS) == [
            "shard 1/1 is saved more than once: a.json, b.json"
        ]


@pytest.mark.unit
class TestCombine:
    def test_merges_what_every_shard_found(self) -> None:
        other = replace(SECOND, scan=Scan(definitions={"c:@F@pong": PONG}))
        assert set(combine([FIRST, other]).definitions) == {"c:@F@ping", "c:@F@pong"}

    def test_merges_in_the_order_of_the_shards_not_of_the_files(self) -> None:
        other = replace(SECOND, scan=Scan(definitions={"c:@F@ping": PONG}))
        assert combine([other, FIRST]).definitions["c:@F@ping"] == PING
