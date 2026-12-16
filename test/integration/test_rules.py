from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from test_trees import (
    BINDING,
    CALLBACK,
    CONSTANT_TABLE,
    COROUTINE,
    DATA_MEMBER,
    DEPENDENT,
    DESTRUCTOR,
    GUARD,
    KINDS,
    MACRO,
    MUTUAL,
    OVERLOADS,
    REDECLARED,
    REGISTRAR,
    RUN,
    SAME_MEMBER,
    TESTED_ONLY,
    TESTED_RUN,
    VIRTUAL,
)

from assert_cpp_definition_is_used.cli import EXIT_SUCCESS

if TYPE_CHECKING:
    from test_fixture_types import ExitCodeOf, StderrOf, StdoutOf

KINDS_FINDINGS = """\
src/main.cpp:2:25: enumerator geo::Color::Green is reached from no root
src/main.cpp:3:6: enumeration geo::Mode is reached from no root
src/main.cpp:3:13: enumerator geo::Mode::Fast is reached from no root
src/main.cpp:4:7: type alias geo::Meters is reached from no root
src/main.cpp:5:13: type alias geo::Count is reached from no root
src/main.cpp:6:7: union geo::Value is reached from no root
src/main.cpp:6:19: data member geo::Value::whole is reached from no root
src/main.cpp:7:8: struct geo::Config is reached from no root
src/main.cpp:8:13: static data member geo::Config::instances is reached from no root
src/main.cpp:9:27: class template geo::Box is reached from no root
src/main.cpp:9:35: data member geo::Box::item is reached from no root
src/main.cpp:10:27: class template partial specialization geo::Box is reached from no root
src/main.cpp:10:41: data member geo::Box::pointer is reached from no root
src/main.cpp:11:20: alias template geo::Boxed is reached from no root
src/main.cpp:12:22: function template geo::twice is reached from no root
src/main.cpp:13:5: variable geo::tally is reached from no root
"""

GUARD_FINDINGS = """\
src/main.cpp:24:9: data member Holder::spare is reached from no root
src/main.cpp:26:8: data member Holder::label is reached from no root
"""


@pytest.mark.integration
class TestReachability:
    def test_two_functions_calling_only_each_other_are_both_dead(
        self, stdout_of: StdoutOf
    ) -> None:
        assert stdout_of(MUTUAL, RUN) == (
            "src/main.cpp:2:6: function ping is reached from no root\n"
            "src/main.cpp:3:6: function pong is reached from no root\n"
        )

    def test_the_overload_nothing_calls_is_dead(self, stdout_of: StdoutOf) -> None:
        assert stdout_of(OVERLOADS, RUN) == (
            "src/main.cpp:2:5: function area is reached from no root\n"
        )

    def test_the_member_of_the_class_nothing_uses_is_dead(self, stdout_of: StdoutOf) -> None:
        assert "member function Square::size is reached" in stdout_of(SAME_MEMBER, RUN)

    def test_the_called_member_of_the_same_name_is_alive(self, stdout_of: StdoutOf) -> None:
        assert "Circle" not in stdout_of(SAME_MEMBER, RUN)

    def test_a_call_from_outside_the_sources_does_not_count(self, stdout_of: StdoutOf) -> None:
        assert "src/lib.cpp:1:5: function tested_only" in stdout_of(TESTED_ONLY, RUN)

    def test_a_call_from_a_listed_source_counts(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(TESTED_ONLY, TESTED_RUN) == EXIT_SUCCESS

    def test_a_callback_registered_by_address_is_alive(self, stdout_of: StdoutOf) -> None:
        assert "on_event" not in stdout_of(CALLBACK, RUN)

    def test_a_callback_nothing_registers_is_dead(self, stdout_of: StdoutOf) -> None:
        assert "src/main.cpp:4:6: function on_idle" in stdout_of(CALLBACK, RUN)

    def test_a_data_member_written_but_never_named_is_dead(self, stdout_of: StdoutOf) -> None:
        assert stdout_of(DATA_MEMBER, RUN) == (
            "src/main.cpp:1:30: data member Pair::second is reached from no root\n"
        )

    def test_a_data_member_read_only_through_a_structured_binding_is_alive(
        self, stdout_of: StdoutOf
    ) -> None:
        assert "Entry::" not in stdout_of(BINDING, RUN)

    def test_a_base_member_read_only_through_a_structured_binding_is_alive(
        self, stdout_of: StdoutOf
    ) -> None:
        assert "Bounds::" not in stdout_of(BINDING, RUN)

    def test_structured_bindings_leave_nothing_dead(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(BINDING, RUN) == EXIT_SUCCESS

    def test_a_constant_table_nothing_reads_is_dead(self, stdout_of: StdoutOf) -> None:
        assert stdout_of(CONSTANT_TABLE, RUN) == (
            "src/main.cpp:1:15: variable kPrimes is reached from no root\n"
        )

    def test_what_a_macro_both_declares_and_defines_leaves_nothing_dead(
        self, exit_code_of: ExitCodeOf
    ) -> None:
        assert exit_code_of(MACRO, RUN) == EXIT_SUCCESS

    def test_reports_each_kind_of_definition(self, stdout_of: StdoutOf) -> None:
        assert stdout_of(KINDS, RUN) == KINDS_FINDINGS


@pytest.mark.integration
class TestCallsTheCompilerMakes:
    def test_a_virtual_override_called_through_its_base_is_alive(
        self, exit_code_of: ExitCodeOf
    ) -> None:
        assert exit_code_of(VIRTUAL, RUN) == EXIT_SUCCESS

    def test_a_destructor_of_a_used_class_is_alive(self, stdout_of: StdoutOf) -> None:
        assert "~Guard" not in stdout_of(DESTRUCTOR, RUN)

    def test_what_a_destructor_calls_is_alive(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(DESTRUCTOR, RUN) == EXIT_SUCCESS

    def test_a_default_constructed_scope_guard_member_is_alive(self, stdout_of: StdoutOf) -> None:
        assert "Holder::names" not in stdout_of(GUARD, RUN)

    def test_a_member_whose_type_has_only_a_destructor_is_alive(self, stdout_of: StdoutOf) -> None:
        assert "Holder::closer" not in stdout_of(GUARD, RUN)

    def test_a_member_whose_type_is_defined_outside_the_trees_is_alive(
        self, stdout_of: StdoutOf
    ) -> None:
        assert "Holder::clock" not in stdout_of(GUARD, RUN)

    def test_only_members_whose_construction_runs_no_code_of_the_project_are_dead(
        self, stdout_of: StdoutOf
    ) -> None:
        assert stdout_of(GUARD, RUN) == GUARD_FINDINGS

    def test_a_static_registrar_runs_before_main(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(REGISTRAR, RUN) == EXIT_SUCCESS

    def test_an_instance_of_a_redeclared_template_keeps_what_it_uses(
        self, exit_code_of: ExitCodeOf
    ) -> None:
        assert exit_code_of(REDECLARED, RUN) == EXIT_SUCCESS

    def test_a_loop_over_a_redeclared_template_falls_back_nowhere(
        self, stderr_of: StderrOf
    ) -> None:
        assert not stderr_of(REDECLARED, ["--verbose", *RUN])

    def test_a_coroutine_reaches_its_promise_type(self, stdout_of: StdoutOf) -> None:
        assert "promise_type" not in stdout_of(COROUTINE, RUN)

    def test_a_coroutine_template_leaves_nothing_dead(self, exit_code_of: ExitCodeOf) -> None:
        assert exit_code_of(COROUTINE, RUN) == EXIT_SUCCESS

    def test_a_dependent_name_counts_as_a_use(self, stdout_of: StdoutOf) -> None:
        assert "Engine::start" not in stdout_of(DEPENDENT, RUN)

    def test_a_dependent_name_leaves_other_names_dead(self, stdout_of: StdoutOf) -> None:
        assert "member function Lamp::stop is reached from no root" in stdout_of(DEPENDENT, RUN)

    def test_verbose_warns_where_it_falls_back(self, stderr_of: StderrOf) -> None:
        complained = stderr_of(DEPENDENT, ["--verbose", *RUN])
        assert "Warning: falling back to every entity named start: src/main.cpp:3:46" in complained
