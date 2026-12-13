from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from test_trees import (
    BROKEN,
    CACHE,
    CACHING,
    COMMANDS,
    DECLARED_RUN,
    MUTUAL,
    POOL_RUN,
    ROOTS,
    RUN,
    STRAY,
    TESTED_ONLY,
    TESTED_RUN,
    WIDE,
    WIDE_RUN,
)

from assert_cpp_definition_is_used.cli import EXIT_ERROR

if TYPE_CHECKING:
    from test_fixture_types import (
        CachedAndFresh,
        ExitCodeOf,
        Filled,
        ReadOnly,
        RunCli,
        Spoiled,
        StderrOf,
        WriteTree,
    )

VERBOSE = ["--verbose", *RUN]
WIDE_VERBOSE = ["--verbose", *WIDE_RUN]
CLEARED = "\nRemoved 1 file(s) this run did not use from the cache.\n"
BEGIN_FALLBACK = "Warning: falling back to every entity named begin: src/main.cpp:117:3\n"
NOTES = "notes.txt"


@pytest.mark.integration
class TestCachedLikeFresh:
    @pytest.mark.parametrize(
        ("files", "args"),
        [
            (MUTUAL, RUN),
            (WIDE, WIDE_RUN),
            (WIDE, POOL_RUN),
            (ROOTS, DECLARED_RUN),
            (TESTED_ONLY, TESTED_RUN),
            (BROKEN, RUN),
            (MUTUAL, ["--count", *RUN]),
        ],
    )
    def test_a_second_run_reports_as_a_fresh_one(
        self, cached_and_fresh: CachedAndFresh, files: dict[str, str], args: list[str]
    ) -> None:
        cached, fresh = cached_and_fresh(files, {}, args)
        assert cached == fresh

    @pytest.mark.parametrize(
        ("files", "changes", "args"),
        [
            (MUTUAL, {"src/main.cpp": "clean/main.cpp"}, RUN),
            (ROOTS, {"include/api.h": "roots/empty.h"}, DECLARED_RUN),
            (COMMANDS, {"src/b.cpp": "commands/a.cpp"}, RUN),
        ],
    )
    def test_a_run_after_a_change_reports_as_a_fresh_one(
        self,
        cached_and_fresh: CachedAndFresh,
        files: dict[str, str],
        changes: dict[str, str],
        args: list[str],
    ) -> None:
        cached, fresh = cached_and_fresh(files, changes, args)
        assert cached == fresh

    def test_a_run_after_a_header_is_gone_reports_as_a_fresh_one(
        self, filled: Filled, run_cli: RunCli
    ) -> None:
        (filled(WIDE, WIDE_RUN) / "src" / "shared.h").unlink()
        assert run_cli([*CACHING, *WIDE_RUN]) == run_cli(WIDE_RUN)


@pytest.mark.integration
class TestReuse:
    def test_a_second_run_reuses_every_unit(self, cached_and_fresh: CachedAndFresh) -> None:
        printed = cached_and_fresh(WIDE, {}, WIDE_VERBOSE)[0][1]
        assert printed.count(" from the cache\n") == 2

    def test_a_second_run_parses_nothing(self, cached_and_fresh: CachedAndFresh) -> None:
        assert "Parsing [" not in cached_and_fresh(WIDE, {}, WIDE_VERBOSE)[0][1]

    def test_a_unit_whose_file_changed_is_parsed_again(
        self, cached_and_fresh: CachedAndFresh
    ) -> None:
        printed = cached_and_fresh(COMMANDS, {"src/b.cpp": "commands/a.cpp"}, VERBOSE)[0][1]
        assert "\nParsing [2/2]: src/b.cpp\n" in printed

    def test_a_unit_whose_files_are_unchanged_is_reused(
        self, cached_and_fresh: CachedAndFresh
    ) -> None:
        printed = cached_and_fresh(COMMANDS, {"src/b.cpp": "commands/a.cpp"}, VERBOSE)[0][1]
        assert "\nReused [1/2]: src/a.cpp from the cache\n" in printed

    def test_a_unit_whose_header_changed_is_parsed_again(
        self, cached_and_fresh: CachedAndFresh
    ) -> None:
        verbose = ["--verbose", *DECLARED_RUN]
        printed = cached_and_fresh(ROOTS, {"include/api.h": "roots/empty.h"}, verbose)[0][1]
        assert "\nParsing [1/1]: src/api.cpp\n" in printed

    def test_verbose_names_the_cache(self, cached_and_fresh: CachedAndFresh) -> None:
        assert f"\nCache: {CACHE}\n" in cached_and_fresh(MUTUAL, {}, VERBOSE)[0][1]

    def test_verbose_warns_of_a_fallback_a_reused_unit_holds(
        self, cached_and_fresh: CachedAndFresh
    ) -> None:
        assert BEGIN_FALLBACK in cached_and_fresh(WIDE, {}, WIDE_VERBOSE)[0][2]

    def test_shards_with_caches_merge_into_what_the_whole_run_reports(
        self, write_tree: WriteTree, run_cli: RunCli
    ) -> None:
        write_tree(WIDE)
        for _ in range(2):
            for index in (1, 2):
                shard = ["--shard", f"{index}/2", "--save", f"shard-{index}.json"]
                run_cli(["--cache", f"cache-{index}", *shard, *WIDE_RUN])
        merged = run_cli([*WIDE_RUN, "--merge", "shard-1.json", "shard-2.json"])
        assert merged == run_cli(WIDE_RUN)


@pytest.mark.integration
class TestSpoiledCache:
    def test_an_entry_that_lost_its_parts_is_parsed_again(self, spoiled: Spoiled) -> None:
        cached, fresh = spoiled(WIDE, "units", {"parts": None}, WIDE_RUN)
        assert cached == fresh

    def test_a_part_that_changed_is_parsed_again(self, spoiled: Spoiled) -> None:
        cached, fresh = spoiled(WIDE, "parts", {"names": {}}, WIDE_RUN)
        assert cached == fresh

    def test_every_unit_whose_part_changed_is_parsed_again(self, spoiled: Spoiled) -> None:
        printed = spoiled(WIDE, "parts", {"names": {}}, WIDE_VERBOSE)[0][1]
        assert printed.count("\nParsing [") == 2


@pytest.mark.integration
class TestPrune:
    def test_removes_what_the_run_did_not_use(self, filled: Filled, run_cli: RunCli) -> None:
        stray = filled(MUTUAL, RUN) / CACHE / "units" / STRAY
        stray.write_text("", encoding="utf-8")
        run_cli([*CACHING, *RUN])
        assert not stray.exists()

    def test_verbose_counts_what_it_removed(self, filled: Filled, run_cli: RunCli) -> None:
        (filled(MUTUAL, RUN) / CACHE / "parts" / STRAY).write_text("", encoding="utf-8")
        assert CLEARED in run_cli([*CACHING, *VERBOSE])[1]

    def test_leaves_a_file_it_did_not_write(self, filled: Filled, run_cli: RunCli) -> None:
        notes = filled(MUTUAL, RUN) / CACHE / "units" / NOTES
        notes.write_text("", encoding="utf-8")
        run_cli([*CACHING, *RUN])
        assert notes.exists()


@pytest.mark.integration
class TestCacheFailures:
    def test_a_cache_inside_a_file_exits_two(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(MUTUAL, ["--cache", "src/main.cpp/cache", *RUN]) == EXIT_ERROR

    def test_a_cache_inside_a_file_is_named(self, stderr_of: StderrOf) -> None:
        complained = stderr_of(MUTUAL, ["--cache", "src/main.cpp/cache", *RUN])
        assert complained.startswith("Error: Cannot use src/main.cpp/cache as a cache: ")

    def test_a_cache_it_cannot_write_is_named(
        self, write_tree: WriteTree, run_cli: RunCli, read_only: ReadOnly
    ) -> None:
        parts = write_tree(MUTUAL) / CACHE / "parts"
        parts.mkdir(parents=True)
        read_only(parts)
        assert run_cli([*CACHING, *RUN])[2].startswith(f"Error: Cannot write {CACHE}/parts/")

    def test_a_cache_it_cannot_clear_is_named(
        self, filled: Filled, run_cli: RunCli, read_only: ReadOnly
    ) -> None:
        units = filled(MUTUAL, RUN) / CACHE / "units"
        (units / STRAY).write_text("", encoding="utf-8")
        read_only(units)
        assert run_cli([*CACHING, *RUN])[2].startswith(f"Error: Cannot clear {CACHE}: ")

    def test_a_cache_with_merge_is_a_usage_error(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(MUTUAL, [*CACHING, *RUN, "--merge", "a.json"]) == EXIT_ERROR
