from __future__ import annotations

import argparse
from typing import TYPE_CHECKING

import pytest
from test_doubles import BINDINGS, LIBCLANG
from test_trees import RUN, SHARD_FILE

from assert_cpp_definition_is_used.cli import (
    EXIT_ERROR,
    EXIT_FINDINGS,
    EXIT_SUCCESS,
    Plan,
    announce,
    create_parser,
    describe,
    prepare,
    settings,
    shard,
)
from assert_cpp_definition_is_used.facts import Definition, Graph, Roots, Scan
from assert_cpp_definition_is_used.scanner import Request, Unit
from assert_cpp_definition_is_used.shards import Saved, read_saved, save

if TYPE_CHECKING:
    from test_fixture_types import DatabaseLists, RunCli, ShardRun

DEAD = Definition(path="/elsewhere/a.cpp", line=3, column=6, kind="function", name="ping")
ELSEWHERE = "/elsewhere/libclang.so"
LINKED = ("--libclang", LIBCLANG)
RELINKED = f"Error: shard-1.json was saved with --libclang {LIBCLANG}, not {ELSEWHERE}\n"
UNITS = [Unit(path=f"/work/src/{name}.cpp", arguments=()) for name in ("a", "b", "c")]
REQUEST = Request(LIBCLANG, BINDINGS, ("/work/src",), ("main",), (), ())
ROOTED = Scan(
    graph=Graph(edges={"c:@main": {"c:@ping"}}),
    roots=Roots(named={"main": {"c:@main"}}),
)


def _args(*argv: str) -> argparse.Namespace:
    return create_parser().parse_args(["--build-dir", "build", *argv])


def _dead() -> Scan:
    return Scan(definitions={"c:@ping": DEAD})


def _sliced(database_lists: DatabaseLists, part: str) -> Plan:
    database_lists(UNITS)
    return prepare(_args("--shard", part, "--save", SHARD_FILE, "src"))


def _announced(capsys: pytest.CaptureFixture[str], plan: Plan) -> str:
    announce(plan, 1)
    return capsys.readouterr().out


def _split(*scans: Scan, linked: tuple[str, ...] = ()) -> list[str]:
    paths = [f"shard-{index}.json" for index in range(1, len(scans) + 1)]
    for index, (path, found) in enumerate(zip(paths, scans), 1):
        units = ("/work/src/a.cpp", "/work/src/b.cpp")
        options = settings(_args(*linked, "src"))
        save(Saved(path, (index, len(scans)), units, options, found))
    return [*RUN, "--merge", *paths]


@pytest.mark.unit
class TestShardOption:
    def test_reads_an_index_and_a_count(self) -> None:
        assert shard("2/5") == (2, 5)

    def test_refuses_an_index_past_the_count(self) -> None:
        with pytest.raises(argparse.ArgumentTypeError):
            shard("6/5")

    def test_refuses_index_zero(self) -> None:
        with pytest.raises(argparse.ArgumentTypeError):
            shard("0/5")

    def test_merge_takes_every_path_named(self) -> None:
        assert _args("src", "--merge", "a.json", "b.json").merge == ["a.json", "b.json"]

    def test_save_and_merge_exclude_each_other(self) -> None:
        with pytest.raises(SystemExit):
            _args("--save", "a.json", "--merge", "b.json", "--", "src")

    def test_a_shard_needs_save(self, run_cli: RunCli) -> None:
        assert run_cli(["--shard", "1/2", *RUN])[0] == EXIT_ERROR

    def test_a_run_needs_a_build_directory_unless_it_merges(self, run_cli: RunCli) -> None:
        assert run_cli(["src"])[0] == EXIT_ERROR


@pytest.mark.unit
class TestSettings:
    def test_resolve_each_root(self) -> None:
        assert settings(_args("--root", "::app::run", "src"))["--root"] == ["app::run"]

    def test_resolve_the_sources(self) -> None:
        assert settings(_args("--sources", "test", "src"))["--sources"] == ["/work/test"]

    def test_name_no_libclang_when_none_is_given(self) -> None:
        assert not settings(_args("src"))["--libclang"]

    def test_name_a_libclang_as_given(self) -> None:
        assert settings(_args("--libclang", LIBCLANG, "src"))["--libclang"] == [LIBCLANG]


@pytest.mark.unit
class TestShardPlan:
    def test_takes_every_countth_unit_from_its_index(self, database_lists: DatabaseLists) -> None:
        assert _sliced(database_lists, "1/2").units == [UNITS[0], UNITS[2]]

    def test_a_later_shard_starts_later(self, database_lists: DatabaseLists) -> None:
        assert _sliced(database_lists, "2/2").units == [UNITS[1]]

    def test_a_shard_past_the_units_takes_none(self, database_lists: DatabaseLists) -> None:
        assert not _sliced(database_lists, "4/4").units

    def test_lists_every_unit_it_split(self, database_lists: DatabaseLists) -> None:
        assert _sliced(database_lists, "2/2").listed == UNITS

    def test_knows_its_place(self, database_lists: DatabaseLists) -> None:
        assert _sliced(database_lists, "2/3").shard == (2, 3)

    def test_announce_names_the_shard(self, capsys: pytest.CaptureFixture[str]) -> None:
        plan = Plan(UNITS[:1], REQUEST, "build/db.json", UNITS[:2], (2, 2))
        expected = "from build/db.json.\nParsing shard 2/2: 1 of them.\n"
        assert expected in _announced(capsys, plan)

    def test_announce_names_no_shard_in_a_whole_run(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert "shard" not in _announced(capsys, Plan(UNITS, REQUEST, "build/db.json", UNITS))


@pytest.mark.unit
@pytest.mark.usefixtures("memory_files")
class TestShardRun:
    def test_saves_what_it_found(self, shard_run: ShardRun) -> None:
        shard_run(_dead())
        assert read_saved(SHARD_FILE).scan == _dead()

    def test_saves_its_place(self, shard_run: ShardRun) -> None:
        shard_run(Scan())
        assert read_saved(SHARD_FILE).shard == (1, 2)

    def test_saves_every_unit_it_split(self, shard_run: ShardRun) -> None:
        shard_run(Scan())
        assert read_saved(SHARD_FILE).units == ("/work/src/a.cpp", "/work/src/b.cpp")

    def test_saves_the_options_it_ran_with(self, shard_run: ShardRun) -> None:
        shard_run(Scan())
        assert read_saved(SHARD_FILE).options == settings(_args("src"))

    def test_exits_zero_whatever_it_found(self, shard_run: ShardRun) -> None:
        assert shard_run(_dead())[0] == EXIT_SUCCESS

    def test_reports_nothing(self, shard_run: ShardRun) -> None:
        assert not shard_run(_dead())[1]

    def test_verbose_names_where_it_saved(self, shard_run: ShardRun) -> None:
        assert "\n\nSaved shard 1/2 to shard-1.json.\n" in shard_run(Scan(), "--verbose")[1]

    def test_a_unit_that_fails_exits_two(self, shard_run: ShardRun) -> None:
        assert shard_run(Scan(errors=["boom"]))[0] == EXIT_ERROR

    def test_a_unit_that_fails_saves_nothing(
        self, shard_run: ShardRun, memory_files: dict[str, str]
    ) -> None:
        shard_run(Scan(errors=["boom"]))
        assert SHARD_FILE not in memory_files

    def test_verbose_counts_the_errors(self, shard_run: ShardRun) -> None:
        assert "\nErrors: 1\n" in shard_run(Scan(errors=["boom"]), "--verbose")[1]


@pytest.mark.unit
@pytest.mark.usefixtures("memory_files")
class TestMergeRun:
    def test_reports_what_no_shard_reaches(self, run_cli: RunCli) -> None:
        assert run_cli(_split(_dead(), Scan()))[1] == f"{describe(DEAD)}\n"

    def test_a_finding_exits_one(self, run_cli: RunCli) -> None:
        assert run_cli(_split(_dead(), Scan()))[0] == EXIT_FINDINGS

    def test_follows_a_root_into_another_shard(self, run_cli: RunCli) -> None:
        assert run_cli(_split(_dead(), ROOTED))[0] == EXIT_SUCCESS

    def test_verbose_names_what_it_checks(self, run_cli: RunCli) -> None:
        printed = run_cli(["--verbose", *_split(Scan(), Scan())])[1]
        assert printed.startswith("Merging 2 saved scan(s).\nChecking definitions under: src\n")

    def test_verbose_names_each_shard_as_it_reads_it(self, run_cli: RunCli) -> None:
        printed = run_cli(["--verbose", *_split(Scan(), Scan())])[1]
        assert "\nRead shard 1/2 from shard-1.json.\nRead shard 2/2 from shard-2.json.\n" in printed

    def test_verbose_counts_every_unit_the_shards_split(self, run_cli: RunCli) -> None:
        printed = run_cli(["--verbose", *_split(Scan(), Scan())])[1]
        assert "\nTranslation units parsed: 2\n" in printed

    def test_takes_the_libclang_the_shards_were_given(self, run_cli: RunCli) -> None:
        assert run_cli(_split(_dead(), Scan(), linked=LINKED))[0] == EXIT_FINDINGS

    def test_checks_a_libclang_it_is_given(self, run_cli: RunCli) -> None:
        merging = ["--libclang", ELSEWHERE, *_split(Scan(), Scan(), linked=LINKED)]
        assert run_cli(merging)[2].startswith(RELINKED)

    def test_a_missing_shard_exits_two(self, run_cli: RunCli) -> None:
        assert run_cli(_split(Scan(), Scan())[:-1])[0] == EXIT_ERROR

    def test_a_missing_shard_is_named(self, run_cli: RunCli) -> None:
        assert run_cli(_split(Scan(), Scan())[:-1])[2] == "Error: no saved scan is shard 2/2\n"

    def test_a_file_it_cannot_read_exits_two(self, run_cli: RunCli) -> None:
        assert run_cli([*RUN, "--merge", "absent.json"])[0] == EXIT_ERROR
