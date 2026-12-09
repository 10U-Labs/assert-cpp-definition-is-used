from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING

import pytest
from test_trees import BROKEN, CLEAN, COROUTINE, FLAG_ENUM, MISSING_UNIT, ROOTS, RUN, SUGAR, WIDE

from assert_cpp_definition_is_used.bindings import MODULE
from assert_cpp_definition_is_used.cli import EXIT_ERROR, EXIT_SUCCESS
from assert_cpp_definition_is_used.scanner import ScanError, load

if TYPE_CHECKING:
    from pathlib import Path

    from test_fixture_types import ExitCodeOf, ScanOf, StderrOf

    from assert_cpp_definition_is_used.scanner import Scan

IN_PROCESS = ["--jobs", "1", *RUN]

WIDE_DEAD = {
    "Base",
    "Base::inherited",
    "Boxed",
    "Counter::part",
    "Counter::whole",
    "Derived",
    "Derived::poke",
    "call_helper",
    "corner",
    "helper_dep",
    "kAnonTwo",
    "loop_dependent",
}

WIDE_FALLBACKS = {
    "begin",
    "convert",
    "coroutine_traits",
    "end",
    "helper_dep",
    "inherited",
    "operator!=",
    "operator()",
    "operator*",
    "operator+",
    "operator++",
    "operator+=",
    "operator-",
    "operator<",
    "operator==",
    "operator[]",
    "promise_type",
    "size",
    "stat",
    "value",
}


def _dead_names(result: Scan) -> set[str]:
    return {definition.name for definition in result.dead()}


def _kind_of(result: Scan, name: str) -> str:
    return next(d.kind for d in result.definitions.values() if d.name == name)


@pytest.mark.integration
class TestLoad:
    def test_keeps_the_named_library(self, libclang: str) -> None:
        assert load(libclang)[0] == libclang

    def test_loads_the_bindings_it_names(self, libclang: str) -> None:
        folder = load(libclang)[1]
        assert sys.modules[MODULE].__file__ == os.path.join(folder, "cindex.py")

    def test_takes_the_bindings_beside_the_library_over_the_python_path(
        self, libclang: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        decoy = tmp_path / "clang"
        decoy.mkdir()
        (decoy / "cindex.py").write_text("", encoding="utf-8")
        monkeypatch.syspath_prepend(str(tmp_path))
        assert load(libclang)[1] != str(decoy)

    def test_a_file_that_is_no_library_is_an_error(
        self, libclang: str, not_a_library: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(sys, "path", [os.path.dirname(load(libclang)[1])])
        with pytest.raises(ScanError, match="as libclang"):
            load(not_a_library)

    def test_no_bindings_beside_the_library_or_on_the_python_path_is_an_error(
        self, not_a_library: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(sys, "path", [])
        with pytest.raises(ScanError, match="^Cannot find clang's Python bindings beside "):
            load(not_a_library)


@pytest.mark.integration
class TestScanOfWideSample:
    def test_reports_exactly_the_dead_definitions(self, scan_of: ScanOf) -> None:
        assert _dead_names(scan_of(WIDE, 1, ())) == WIDE_DEAD

    def test_falls_back_on_each_dependent_name(self, scan_of: ScanOf) -> None:
        assert {site.name for site in scan_of(WIDE, 1, ()).sites} == WIDE_FALLBACKS

    def test_names_no_fallback_outside_the_trees(self, scan_of: ScanOf) -> None:
        assert "measure" not in {site.name for site in scan_of(WIDE, 1, ()).sites}

    def test_roots_the_variables_initialized_by_a_call(self, scan_of: ScanOf) -> None:
        assert scan_of(WIDE, 1, ()).roots.initialized == {"c:@computed", "c:@via"}

    def test_roots_main(self, scan_of: ScanOf) -> None:
        assert scan_of(WIDE, 1, ()).roots.named == {"main": {"c:@F@main#"}}

    def test_parses_without_errors(self, scan_of: ScanOf) -> None:
        assert not scan_of(WIDE, 1, ()).errors

    def test_keys_a_file_local_function_by_its_file(self, scan_of: ScanOf) -> None:
        keys = scan_of(WIDE, 1, ()).definitions
        assert any(key.endswith("counter.cpp") and "file_local" in key for key in keys)

    def test_names_an_anonymous_namespace(self, scan_of: ScanOf) -> None:
        names = {d.name for d in scan_of(WIDE, 1, ()).definitions.values()}
        assert "(anonymous namespace)::hidden" in names

    def test_labels_a_constructor_template(self, scan_of: ScanOf) -> None:
        assert _kind_of(scan_of(WIDE, 1, ()), "Maker::Maker") == "member function template"

    def test_labels_a_conversion_function(self, scan_of: ScanOf) -> None:
        assert _kind_of(scan_of(WIDE, 1, ()), "Flag::operator bool") == "conversion function"

    def test_labels_a_destructor(self, scan_of: ScanOf) -> None:
        assert _kind_of(scan_of(WIDE, 1, ()), "Counter::~Counter") == "destructor"

    def test_labels_an_explicit_specialization_by_its_own_kind(self, scan_of: ScanOf) -> None:
        kinds = {d.kind for d in scan_of(WIDE, 1, ()).definitions.values() if d.name == "Holder"}
        assert kinds == {"class template", "class template partial specialization", "struct"}

    def test_a_pool_reports_what_one_process_does(self, scan_of: ScanOf) -> None:
        assert _dead_names(scan_of(WIDE, 2, ())) == WIDE_DEAD

    @pytest.mark.usefixtures("quick_heartbeat")
    def test_waiting_on_a_slow_unit_changes_nothing(self, scan_of: ScanOf) -> None:
        assert _dead_names(scan_of(WIDE, 1, ())) == WIDE_DEAD


@pytest.mark.integration
class TestScanOfOtherSamples:
    def test_a_coroutine_template_reaches_its_promise(self, scan_of: ScanOf) -> None:
        assert not scan_of(COROUTINE, 1, ()).dead()

    def test_a_header_roots_what_it_declares(self, scan_of: ScanOf) -> None:
        assert _dead_names(scan_of(ROOTS, 1, ("include/api.h",))) == {"app::idle", "run"}

    def test_a_named_root_matches_its_qualified_name(self, scan_of: ScanOf) -> None:
        assert set(scan_of(ROOTS, 1, ()).roots.named) == {"app::run"}

    def test_a_parse_error_is_collected(self, scan_of: ScanOf) -> None:
        assert "use of undeclared identifier" in scan_of(BROKEN, 1, ()).errors[0]

    def test_a_missing_source_file_is_collected(self, scan_of: ScanOf) -> None:
        assert "cannot parse" in scan_of(MISSING_UNIT, 1, ()).errors[0]


@pytest.mark.integration
class TestBindings:
    def test_their_own_walk_a_sum_with_a_sizeof(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(SUGAR, IN_PROCESS) == EXIT_SUCCESS

    @pytest.mark.usefixtures("bindings_without_new_kinds")
    def test_a_node_of_a_kind_they_do_not_list_is_walked_past(self, scan_of: ScanOf) -> None:
        assert _dead_names(scan_of(FLAG_ENUM, 1, ())) == {"Flags::B"}

    @pytest.mark.usefixtures("bindings_without_new_kinds")
    def test_a_type_of_a_kind_they_do_not_list_is_walked_past(
        self, exit_code_of: ExitCodeOf
    ) -> None:
        assert exit_code_of(SUGAR, IN_PROCESS) == EXIT_SUCCESS

    @pytest.mark.usefixtures("other_from_result")
    def test_ones_taking_the_other_form_of_from_result_report_the_same(
        self, scan_of: ScanOf
    ) -> None:
        assert _dead_names(scan_of(WIDE, 1, ())) == WIDE_DEAD

    @pytest.mark.usefixtures("unknown_bindings")
    def test_ones_it_cannot_call_stop_the_run(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(CLEAN, IN_PROCESS) == EXIT_ERROR

    @pytest.mark.usefixtures("unknown_bindings")
    def test_ones_it_cannot_call_name_the_unit(self, stderr_of: StderrOf) -> None:
        assert "Error: src/main.cpp: cannot walk: TypeError: " in stderr_of(CLEAN, IN_PROCESS)
