from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from test_trees import (
    BROKEN,
    CLEAN,
    DECLARED_RUN,
    MUTUAL,
    NAMED_RUN,
    ROOTS,
    RUN,
    SHARD_FILE,
    SHARD_RUN,
    TESTED_ONLY,
    TESTED_RUN,
    TWO_SHARDS,
    WIDE,
    WIDE_RUN,
)

from assert_cpp_definition_is_used.cli import EXIT_ERROR, EXIT_SUCCESS

if TYPE_CHECKING:
    from test_fixture_types import (
        ExitCodeOf,
        MergeAfter,
        MergeBare,
        MergeChanged,
        RunCli,
        StderrOf,
        StdoutOf,
        WholeAndSplit,
        WriteTree,
    )

FOLLOWING = "Following references from the roots."
TWICE = "Error: shard 1/1 is saved more than once: a.json, b.json\n"
COUNTS = "Error: the saved scans are shards of different counts: 2, 3\n"
UNITS = "Error: the saved scans split different lists of translation units\n"
ROOT = f"Error: {SHARD_FILE} was saved with --root app::run, not main\n"
ELSEWHERE = "/elsewhere/libclang.so"
APART = f"Error: the saved scans were saved with different --libclang: {SHARD_FILE}: {ELSEWHERE}; "


def _summary(printed: str) -> str:
    return printed[printed.index(FOLLOWING) :]


@pytest.mark.integration
class TestSplitLikeWhole:
    @pytest.mark.parametrize("count", [1, 2, 3])
    def test_shards_of_the_wide_program_report_as_the_whole_run(
        self, whole_and_split: WholeAndSplit, count: int
    ) -> None:
        whole, split = whole_and_split(WIDE, count, WIDE_RUN)
        assert split == whole

    @pytest.mark.parametrize(
        ("files", "args"),
        [
            (ROOTS, DECLARED_RUN),
            (TESTED_ONLY, TESTED_RUN),
            (CLEAN, ["--root", "nowhere", *RUN]),
            (MUTUAL, ["--count", *RUN]),
            (MUTUAL, ["--fail-fast", "--quiet", *RUN]),
        ],
    )
    def test_two_shards_report_as_the_whole_run(
        self, whole_and_split: WholeAndSplit, files: dict[str, str], args: list[str]
    ) -> None:
        whole, split = whole_and_split(files, 2, args)
        assert split == whole

    def test_two_shards_summarize_as_the_whole_run(self, whole_and_split: WholeAndSplit) -> None:
        whole, split = whole_and_split(WIDE, 2, ["--verbose", *WIDE_RUN])
        assert _summary(split[1]) == _summary(whole[1])

    def test_a_definition_used_only_from_another_shard_is_alive(
        self, merge_after: MergeAfter
    ) -> None:
        assert "Counter::bump" not in merge_after(WIDE, TWO_SHARDS, WIDE_RUN)[1]

    def test_a_root_in_another_shard_reaches_its_definitions(
        self, merge_after: MergeAfter
    ) -> None:
        assert "counter_entry" not in merge_after(WIDE, TWO_SHARDS, WIDE_RUN)[1]


@pytest.mark.integration
class TestShardRun:
    def test_reports_nothing(self, stdout_of: StdoutOf) -> None:
        assert not stdout_of(MUTUAL, SHARD_RUN)

    def test_exits_zero_over_dead_definitions(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(MUTUAL, SHARD_RUN) == EXIT_SUCCESS

    def test_verbose_names_its_slice(self, stdout_of: StdoutOf) -> None:
        assert "\nParsing shard 1/2: 1 of them.\n" in stdout_of(WIDE, ["--verbose", *SHARD_RUN])

    def test_verbose_names_where_it_saved(self, stdout_of: StdoutOf) -> None:
        printed = stdout_of(MUTUAL, ["--verbose", *SHARD_RUN])
        assert printed.endswith(f"\n\nSaved shard 1/2 to {SHARD_FILE}.\n")

    def test_a_unit_that_fails_exits_two(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(BROKEN, SHARD_RUN) == EXIT_ERROR

    def test_verbose_counts_the_errors(self, stdout_of: StdoutOf) -> None:
        assert "\nErrors: 1\n" in stdout_of(BROKEN, ["--verbose", *SHARD_RUN])

    def test_a_file_it_cannot_write_is_named(self, stderr_of: StderrOf) -> None:
        complained = stderr_of(MUTUAL, ["--save", "absent/shard.json", *RUN])
        assert complained.startswith("Error: Cannot write absent/shard.json: ")

    def test_needs_save(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(MUTUAL, ["--shard", "1/2", *RUN]) == EXIT_ERROR

    def test_an_index_past_the_count_is_a_usage_error(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(MUTUAL, ["--shard", "3/2", "--save", SHARD_FILE, *RUN]) == EXIT_ERROR

    def test_a_run_needs_a_build_directory_unless_it_merges(
        self, exit_code_of: ExitCodeOf
    ) -> None:
        assert exit_code_of(MUTUAL, ["src"]) == EXIT_ERROR


@pytest.mark.integration
class TestMergeRun:
    def test_verbose_names_what_it_checks(self, merge_after: MergeAfter) -> None:
        printed = merge_after(MUTUAL, TWO_SHARDS, ["--verbose", *RUN])[1]
        assert printed.startswith("Merging 2 saved scan(s).\nChecking definitions under: src\n")

    def test_verbose_names_each_shard_as_it_reads_it(self, merge_after: MergeAfter) -> None:
        printed = merge_after(WIDE, TWO_SHARDS, ["--verbose", *WIDE_RUN])[1]
        assert "\nRead shard 2/2 from shard-2.json.\n" in printed

    def test_a_missing_shard_is_named(self, merge_after: MergeAfter) -> None:
        complained = merge_after(MUTUAL, {SHARD_FILE: "1/2"}, RUN)[2]
        assert complained == "Error: no saved scan is shard 2/2\n"

    def test_a_shard_saved_twice_is_named(self, merge_after: MergeAfter) -> None:
        assert merge_after(MUTUAL, {"a.json": "1/1", "b.json": "1/1"}, RUN)[2] == TWICE

    def test_shards_of_different_counts_are_named(self, merge_after: MergeAfter) -> None:
        assert merge_after(MUTUAL, {"a.json": "1/2", "b.json": "1/3"}, RUN)[2] == COUNTS

    def test_shards_that_split_different_units_are_named(
        self, merge_changed: MergeChanged
    ) -> None:
        assert merge_changed(MUTUAL, {"units": []}, RUN)[2] == UNITS

    def test_a_scan_of_another_release_is_refused(self, merge_changed: MergeChanged) -> None:
        complained = merge_changed(MUTUAL, {"version": "0"}, RUN)[2]
        assert complained.startswith(f"Error: {SHARD_FILE} was saved by version 0, not ")

    def test_a_malformed_scan_is_refused(self, merge_changed: MergeChanged) -> None:
        complained = merge_changed(MUTUAL, {"scan": None}, RUN)[2]
        assert complained.startswith(f"Error: {SHARD_FILE} holds a malformed scan: ")

    def test_a_file_of_another_kind_is_refused(self, stderr_of: StderrOf) -> None:
        complained = stderr_of(MUTUAL, [*RUN, "--merge", "build/compile_commands.json"])
        assert complained == "Error: build/compile_commands.json holds no scan saved by --save\n"

    def test_a_missing_file_is_named(self, stderr_of: StderrOf) -> None:
        complained = stderr_of(MUTUAL, [*RUN, "--merge", "absent.json"])
        assert complained.startswith("Error: Cannot read absent.json: ")

    def test_given_no_libclang_reports_as_the_whole_run(
        self, merge_bare: MergeBare, run_cli: RunCli
    ) -> None:
        assert merge_bare(MUTUAL, None, RUN) == run_cli(RUN)

    def test_given_no_libclang_names_shards_given_different_ones(
        self, merge_bare: MergeBare
    ) -> None:
        assert merge_bare(MUTUAL, ELSEWHERE, RUN)[2].startswith(APART)

    def test_a_shard_saved_with_other_roots_is_named(
        self, write_tree: WriteTree, run_cli: RunCli
    ) -> None:
        write_tree(ROOTS)
        run_cli(["--save", SHARD_FILE, *NAMED_RUN])
        assert run_cli([*RUN, "--merge", SHARD_FILE])[2] == ROOT
