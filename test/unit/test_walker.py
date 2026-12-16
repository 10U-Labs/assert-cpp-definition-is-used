from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest
from test_doubles import (
    BINDINGS,
    ERROR,
    FATAL,
    SOURCE,
    TK,
    WARNING,
    BrokenCursor,
    FakeCursor,
    FakeDiagnostic,
    FakeIndex,
    FakeLibrary,
    FakeLocation,
    FakeType,
    FakeTypes,
    K,
    LoadFailure,
    Methods,
    Redeclarations,
    entity,
    reference,
    translation_unit,
    unlisted,
)

from assert_cpp_definition_is_used.facts import Definition, Site
from assert_cpp_definition_is_used.scanner import (
    Request,
    ScanError,
    Unit,
    Walker,
    qualified_name,
)

if TYPE_CHECKING:
    from clang.cindex import Cursor, Index
    from test_doubles import FakeTranslationUnit

    from assert_cpp_definition_is_used.facts import Scan
    from assert_cpp_definition_is_used.scanner import Library

HEADER = "/work/src/api.h"
OUTSIDE = "/work/include/outside.h"
REQUEST = Request(
    libclang="libclang.so",
    bindings=BINDINGS,
    trees=("/work/src",),
    root_names=("main", "app::run"),
    root_headers=(HEADER,),
    exclude=("*.pb.cc",),
)
UNIT = Unit(path=SOURCE, arguments=())
DEPENDENT = FakeTypes(type=FakeType(TK.DEPENDENT))
UNLISTED_TYPE = FakeTypes(type=FakeType(None))
RANGE_FALLBACKS = {"begin", "end", "operator!=", "operator*", "operator++", "operator=="}
AWAITED = {"c:@await_ready", "c:@await_resume", "c:@await_suspend"}
BROKEN_WALK = "^src/main.cpp: cannot walk: RuntimeError: the walk broke$"

PONG = entity(K.FUNCTION_DECL, "pong")
AREA = entity(K.CXX_METHOD, "area")
SHAPE = entity(K.CLASS_DECL, "Shape", AREA)
TWICE = entity(K.FUNCTION_DECL, "twice", usr="c:@F@twice<#I>#I#")
TWICE_TEMPLATE = entity(K.FUNCTION_TEMPLATE, "twice", usr="c:@FT@>1#Ttwice#t0.0#")
GET = entity(K.CXX_METHOD, "get", usr="c:@S@Box>#I@F@get#")
BOX_OF_INT = entity(K.STRUCT_DECL, "Box", GET, usr="c:@S@Box>#I")
BOX = entity(K.CLASS_TEMPLATE, "Box", usr="c:@ST>1#T@Box")
REDECLARED_BOX = entity(
    K.CLASS_TEMPLATE,
    "Box",
    usr="c:@ST>1#T@Box",
    at=FakeLocation(SOURCE, 7, 27),
    redeclarations=Redeclarations(definition=BOX),
)
EARLY_BOX_OF_INT = entity(
    K.STRUCT_DECL, "Box", usr="c:@S@Box>#I", at=FakeLocation(SOURCE, 7, 27)
)
HOLDER = entity(K.CLASS_TEMPLATE, "Holder", at=FakeLocation(SOURCE, 3, 8))
HOLDER_OF_INT = entity(
    K.STRUCT_DECL, "Holder", usr="c:@S@Holder>#I", at=FakeLocation(SOURCE, 9, 8)
)
ITERATOR = entity(
    K.CLASS_DECL,
    "Iter",
    entity(K.CXX_METHOD, "operator!="),
    entity(K.CXX_METHOD, "operator*"),
    entity(K.CXX_METHOD, "operator++"),
)
VECTOR = entity(
    K.CLASS_DECL,
    "Vec",
    entity(K.CXX_METHOD, "begin", types=FakeTypes(result=FakeType(declaration=ITERATOR))),
    entity(K.CXX_METHOD, "end"),
)
VECTOR_OF_INT = entity(K.CLASS_DECL, "Vec", usr="c:@S@Vec>#I")
REDECLARED_VECTOR = entity(
    K.CLASS_TEMPLATE,
    "Vec",
    at=FakeLocation(SOURCE, 7, 27),
    redeclarations=Redeclarations(definition=VECTOR),
)
AWAITER = entity(
    K.STRUCT_DECL,
    "Awaiter",
    entity(K.CXX_METHOD, "await_ready"),
    entity(K.CXX_METHOD, "await_resume"),
    entity(K.CXX_METHOD, "await_suspend"),
)
PROMISE = entity(
    K.STRUCT_DECL,
    "promise_type",
    entity(K.CXX_METHOD, "get_return_object"),
    entity(K.CXX_METHOD, "initial_suspend", types=FakeTypes(result=FakeType(declaration=AWAITER))),
)
TASK = entity(K.STRUCT_DECL, "Task", PROMISE)
ALIASED_PROMISE = entity(K.STRUCT_DECL, "Promise", entity(K.CXX_METHOD, "return_void"))
ALIAS_TASK = entity(
    K.STRUCT_DECL,
    "AliasTask",
    entity(
        K.TYPE_ALIAS_DECL,
        "promise_type",
        types=FakeTypes(underlying=FakeType(declaration=ALIASED_PROMISE)),
    ),
)
ENTRY = entity(
    K.STRUCT_DECL,
    "KeywordEntry",
    entity(K.FIELD_DECL, "kind"),
    entity(K.FIELD_DECL, "min_version"),
    entity(K.CXX_METHOD, "valid"),
)
BOUNDS = entity(K.STRUCT_DECL, "Bounds", entity(K.FIELD_DECL, "low"), entity(K.FIELD_DECL, "high"))
SPAN = entity(
    K.STRUCT_DECL,
    "Span",
    reference(K.CXX_BASE_SPECIFIER, None, types=FakeTypes(type=FakeType(declaration=BOUNDS))),
)
BOUND = {"c:@kind", "c:@min_version"}
WRITTEN_DEFAULT = Methods(default_constructor=True)
DEFAULTED_DEFAULT = Methods(default_constructor=True, defaulted=True)


def _walker(library: FakeLibrary | None = None) -> Walker:
    return Walker(REQUEST, cast("Library", library or FakeLibrary()))


def _parsed(outcome: FakeTranslationUnit | Exception) -> Scan:
    walker = _walker()
    walker.scan_unit(cast("Index", FakeIndex({SOURCE: outcome})), UNIT)
    return walker.scan


def _walked(*top: FakeCursor, library: FakeLibrary | None = None) -> Scan:
    walker = _walker(library)
    walker.scan_unit(cast("Index", FakeIndex({SOURCE: translation_unit(*top)})), UNIT)
    return walker.scan


def _in_ping(*body: FakeCursor, library: FakeLibrary | None = None) -> Scan:
    return _walked(entity(K.FUNCTION_DECL, "ping", *body), library=library)


def _cursor(fake: FakeCursor) -> Cursor:
    return cast("Cursor", fake)


def _looping_over(over: FakeType, library: FakeLibrary | None = None) -> Scan:
    loop = reference(
        K.CXX_FOR_RANGE_STMT,
        None,
        FakeCursor(K.DECL_STMT),
        reference(K.UNEXPOSED_EXPR, None, types=FakeTypes(type=over)),
        FakeCursor(K.COMPOUND_STMT),
    )
    return _in_ping(loop, library=library)


def _looping_over_an_instance_of(template: FakeCursor) -> Scan:
    library = FakeLibrary(templates={VECTOR_OF_INT: template})
    return _looping_over(FakeType(declaration=VECTOR_OF_INT), library)


def _coroutine_returning(task: FakeCursor | None) -> Scan:
    body = (FakeCursor(K.COMPOUND_STMT), FakeCursor(K.UNEXPOSED_STMT))
    returned = FakeTypes(result=FakeType(declaration=task))
    return _walked(entity(K.FUNCTION_DECL, "tick", *body, types=returned))


def _binding(over: FakeType, *before: FakeCursor) -> Scan:
    decomposition = FakeCursor(
        K.UNEXPOSED_DECL,
        children=[
            *before,
            FakeCursor(K.UNEXPOSED_DECL, "kind"),
            FakeCursor(K.UNEXPOSED_DECL, "min_ver"),
            reference(K.UNEXPOSED_EXPR, None, types=FakeTypes(type=over)),
        ],
    )
    return _in_ping(FakeCursor(K.DECL_STMT, children=[decomposition]))


def _holding(*declarations: FakeCursor | None) -> Scan:
    fields = (
        entity(
            K.FIELD_DECL,
            f"member{number}",
            types=FakeTypes(type=FakeType(declaration=declaration)),
        )
        for number, declaration in enumerate(declarations)
    )
    return _walked(entity(K.CLASS_DECL, "FrameGuard", *fields))


def _guard(*members: FakeCursor, at: FakeLocation | None = None) -> FakeCursor:
    return entity(K.CLASS_DECL, "LocalNameFrame", *members, at=at)


def _with_error(severity: int, where: FakeLocation, *top: FakeCursor) -> FakeTranslationUnit:
    diagnostic = FakeDiagnostic(severity, "use of undeclared identifier 'missing'", where)
    return translation_unit(*top, diagnostics=(diagnostic,))


@pytest.mark.unit
class TestParsing:
    def test_a_unit_libclang_cannot_parse_is_an_error(self) -> None:
        failure = LoadFailure("Error parsing translation unit.")
        assert _parsed(failure).errors == [
            "src/main.cpp: cannot parse: Error parsing translation unit."
        ]

    def test_an_error_is_placed_where_libclang_puts_it(self) -> None:
        unit = _with_error(ERROR, FakeLocation("/work/include/coro.h", 3, 4))
        assert _parsed(unit).errors == [
            "include/coro.h:3:4: use of undeclared identifier 'missing'"
        ]

    def test_an_error_with_no_file_is_placed_at_the_unit(self) -> None:
        unit = _with_error(FATAL, FakeLocation(None, 0, 0))
        assert _parsed(unit).errors == ["src/main.cpp:0:0: use of undeclared identifier 'missing'"]

    def test_a_walk_that_breaks_names_the_unit(self) -> None:
        with pytest.raises(ScanError, match=BROKEN_WALK):
            _parsed(translation_unit(BrokenCursor(K.NAMESPACE)))

    def test_a_warning_is_no_error(self) -> None:
        assert not _parsed(_with_error(WARNING, FakeLocation())).errors

    def test_a_unit_with_an_error_is_not_walked(self) -> None:
        ping = entity(K.FUNCTION_DECL, "ping", definition=True)
        assert not _parsed(_with_error(ERROR, FakeLocation(), ping)).definitions

    def test_a_unit_with_only_a_warning_is_walked(self) -> None:
        ping = entity(K.FUNCTION_DECL, "ping", definition=True)
        unit = _with_error(WARNING, FakeLocation(), ping)
        assert "c:@ping" in _parsed(unit).definitions

    def test_a_walker_that_keeps_nothing_forgets_each_unit_it_walked(self) -> None:
        walker = _walker()
        index = cast("Index", FakeIndex({SOURCE: translation_unit(PONG)}))
        walker.scan_unit(index, UNIT)
        walker.scan_unit(index, UNIT)
        assert not walker.ledger.facts


@pytest.mark.unit
class TestDefinitions:
    def test_reports_a_function_definition(self) -> None:
        ping = entity(K.FUNCTION_DECL, "ping", at=FakeLocation(SOURCE, 2, 6), definition=True)
        assert _walked(ping).definitions == {
            "c:@ping": Definition(path=SOURCE, line=2, column=6, kind="function", name="ping")
        }

    def test_a_declaration_is_not_reported(self) -> None:
        assert not _walked(entity(K.FUNCTION_DECL, "ping")).definitions

    def test_a_definition_outside_the_trees_is_not_reported(self) -> None:
        ping = entity(K.FUNCTION_DECL, "ping", at=FakeLocation(OUTSIDE), definition=True)
        assert not _walked(ping).definitions

    def test_a_definition_in_an_excluded_file_is_not_reported(self) -> None:
        where = FakeLocation("/work/src/gen.pb.cc")
        assert not _walked(entity(K.FUNCTION_DECL, "ping", at=where, definition=True)).definitions

    def test_a_definition_in_no_file_is_not_reported(self) -> None:
        ping = entity(K.FUNCTION_DECL, "ping", at=FakeLocation(None), definition=True)
        assert not _walked(ping).definitions

    def test_an_unnamed_definition_is_not_reported(self) -> None:
        spelling = "(unnamed struct at main.cpp:1:1)"
        unnamed = entity(K.STRUCT_DECL, spelling, usr="c:@S@Sa", definition=True)
        assert not _walked(unnamed).definitions

    def test_an_entity_with_no_usr_is_skipped(self) -> None:
        assert not _walked(entity(K.FUNCTION_DECL, "ping", usr="", definition=True)).graph.names

    def test_an_entity_met_twice_at_one_place_is_walked_once(self) -> None:
        again = entity(K.FUNCTION_DECL, "ping", reference(K.CALL_EXPR, PONG))
        assert "c:@ping" not in _walked(entity(K.FUNCTION_DECL, "ping"), again).graph.edges

    def test_a_definition_at_the_place_of_its_declaration_is_walked(self) -> None:
        defined = entity(K.FUNCTION_DECL, "ping", reference(K.CALL_EXPR, PONG), definition=True)
        walked = _walked(entity(K.FUNCTION_DECL, "ping"), defined)
        assert walked.graph.edges["c:@ping"] == {"c:@pong"}

    def test_a_definition_met_twice_at_one_place_is_walked_once(self) -> None:
        first = entity(K.FUNCTION_DECL, "ping", definition=True)
        again = entity(K.FUNCTION_DECL, "ping", reference(K.CALL_EXPR, PONG), definition=True)
        assert "c:@ping" not in _walked(first, again).graph.edges

    def test_files_each_entity_under_its_spelling(self) -> None:
        whole = entity(K.FUNCTION_DECL, "area", usr="c:@F@area#I#", definition=True)
        real = entity(K.FUNCTION_DECL, "area", usr="c:@F@area#d#", definition=True)
        assert _walked(whole, real).graph.names == {"area": {"c:@F@area#I#", "c:@F@area#d#"}}

    def test_keys_a_file_local_entity_by_its_file(self) -> None:
        helper = entity(K.FUNCTION_DECL, "helper", usr="c:main.cpp@F@helper#", definition=True)
        assert set(_walked(helper).definitions) == {"c:main.cpp@F@helper#@/work/src/main.cpp"}

    def test_keys_a_file_local_entity_by_its_first_declaration(self) -> None:
        usr = "c:shared.h@F@helper#"
        first = entity(K.FUNCTION_DECL, "helper", usr=usr, at=FakeLocation("/work/src/shared.h"))
        redeclarations = Redeclarations(first=first)
        helper = entity(
            K.FUNCTION_DECL, "helper", usr=usr, redeclarations=redeclarations, definition=True
        )
        assert set(_walked(helper).definitions) == {f"{usr}@/work/src/shared.h"}


@pytest.mark.unit
class TestLabels:
    def test_labels_a_member_function(self) -> None:
        shape = entity(K.CLASS_DECL, "Shape", entity(K.CXX_METHOD, "area", definition=True))
        assert _walked(shape).definitions["c:@area"].kind == "member function"

    def test_labels_a_member_function_template(self) -> None:
        maker = entity(K.CLASS_DECL, "Maker", entity(K.FUNCTION_TEMPLATE, "make", definition=True))
        assert _walked(maker).definitions["c:@make"].kind == "member function template"

    def test_labels_a_function_template(self) -> None:
        twice = entity(K.FUNCTION_TEMPLATE, "twice", definition=True)
        assert _walked(twice).definitions["c:@twice"].kind == "function template"

    def test_labels_a_static_data_member(self) -> None:
        config = entity(K.STRUCT_DECL, "Config", entity(K.VAR_DECL, "count", definition=True))
        assert _walked(config).definitions["c:@count"].kind == "static data member"

    def test_labels_a_typedef_as_a_type_alias(self) -> None:
        meters = entity(K.TYPEDEF_DECL, "Meters", definition=True)
        assert _walked(meters).definitions["c:@Meters"].kind == "type alias"

    def test_labels_an_enumerator(self) -> None:
        green = entity(K.ENUM_CONSTANT_DECL, "Green", definition=True)
        assert _walked(entity(K.ENUM_DECL, "Color", green)).definitions["c:@Green"].kind == (
            "enumerator"
        )


@pytest.mark.unit
class TestQualifiedName:
    def test_joins_the_enclosing_scopes(self) -> None:
        area = entity(K.CXX_METHOD, "area")
        entity(K.NAMESPACE, "geo", entity(K.CLASS_DECL, "Shape", area))
        assert qualified_name(_cursor(area)) == "geo::Shape::area"

    def test_names_an_anonymous_namespace(self) -> None:
        hidden = entity(K.FUNCTION_DECL, "hidden")
        entity(K.NAMESPACE, "", hidden)
        assert qualified_name(_cursor(hidden)) == "(anonymous namespace)::hidden"

    def test_leaves_out_an_unnamed_class(self) -> None:
        part = entity(K.FIELD_DECL, "part")
        entity(K.CLASS_DECL, "Counter", entity(K.UNION_DECL, "", part, usr="c:@U@Ua"))
        assert qualified_name(_cursor(part)) == "Counter::part"


@pytest.mark.unit
class TestEnclosing:
    def test_a_member_reaches_its_class(self) -> None:
        assert _walked(SHAPE).graph.edges["c:@area"] == {"c:@Shape"}

    def test_a_class_reaches_its_constructor(self) -> None:
        built = entity(K.CONSTRUCTOR, "Shape", usr="c:@S@Shape@F@Shape#")
        shape = entity(K.CLASS_DECL, "Shape", built)
        assert _walked(shape).graph.edges["c:@Shape"] == {"c:@S@Shape@F@Shape#"}

    def test_a_class_reaches_its_destructor(self) -> None:
        shape = entity(K.CLASS_DECL, "Shape", entity(K.DESTRUCTOR, "~Shape"))
        assert _walked(shape).graph.edges["c:@Shape"] == {"c:@~Shape"}

    def test_a_class_reaches_its_constructor_template(self) -> None:
        built = entity(K.FUNCTION_TEMPLATE, "Maker<T>", usr="c:@S@Maker@FT@Maker")
        maker = entity(K.CLASS_DECL, "Maker", built)
        assert _walked(maker).graph.edges["c:@Maker"] == {"c:@S@Maker@FT@Maker"}

    def test_a_class_does_not_reach_a_member_function_template(self) -> None:
        maker = entity(K.CLASS_DECL, "Maker", entity(K.FUNCTION_TEMPLATE, "make"))
        assert "c:@Maker" not in _walked(maker).graph.edges

    def test_a_class_reaches_its_virtual_member(self) -> None:
        draw = entity(K.CXX_METHOD, "draw", methods=Methods(virtual=True))
        assert _walked(entity(K.CLASS_DECL, "Shape", draw)).graph.edges["c:@Shape"] == {"c:@draw"}

    def test_a_class_does_not_reach_a_plain_member(self) -> None:
        assert "c:@Shape" not in _walked(SHAPE).graph.edges

    def test_an_enumerator_reaches_its_enumeration(self) -> None:
        color = entity(K.ENUM_DECL, "Color", entity(K.ENUM_CONSTANT_DECL, "Green"))
        assert _walked(color).graph.edges["c:@Green"] == {"c:@Color"}

    def test_a_class_reaches_its_base(self) -> None:
        base = entity(K.CLASS_DECL, "Base")
        named = FakeCursor(K.CXX_BASE_SPECIFIER, children=[reference(K.TYPE_REF, base)])
        derived = entity(K.CLASS_DECL, "Derived", named)
        assert _walked(derived).graph.edges["c:@Derived"] == {"c:@Base"}

    def test_a_statement_outside_every_entity_is_ignored(self) -> None:
        checked = FakeCursor(K.STATIC_ASSERT, children=[reference(K.CALL_EXPR, PONG)])
        assert not _walked(checked).graph.edges


@pytest.mark.unit
class TestRoots:
    def test_main_is_a_named_root(self) -> None:
        assert _walked(entity(K.FUNCTION_DECL, "main")).roots.named == {"main": {"c:@main"}}

    def test_a_qualified_root_matches_its_full_name(self) -> None:
        run = entity(K.FUNCTION_DECL, "run", usr="c:@N@app@F@run#")
        named = _walked(entity(K.NAMESPACE, "app", run)).roots.named
        assert named == {"app::run": {"c:@N@app@F@run#"}}

    def test_a_function_sharing_only_the_last_name_is_no_root(self) -> None:
        assert not _walked(entity(K.FUNCTION_DECL, "run")).roots.named

    def test_a_function_declared_in_a_root_header_is_a_root(self) -> None:
        opened = entity(K.FUNCTION_DECL, "open", at=FakeLocation(HEADER))
        assert _walked(opened).roots.declared == {HEADER: {"c:@open"}}

    def test_a_class_declared_in_a_root_header_is_no_root(self) -> None:
        assert not _walked(entity(K.CLASS_DECL, "Api", at=FakeLocation(HEADER))).roots.declared


@pytest.mark.unit
class TestInitializers:
    def test_a_variable_initialized_by_a_call_is_a_root(self) -> None:
        call = reference(K.CALL_EXPR, entity(K.FUNCTION_DECL, "compute"))
        computed = entity(K.VAR_DECL, "computed", call, definition=True)
        assert _walked(computed).roots.initialized == {"c:@computed"}

    def test_a_variable_initialized_by_a_constexpr_call_is_no_root(self) -> None:
        square = entity(K.FUNCTION_DECL, "square", leading=("constexpr", "int"))
        squared = entity(K.VAR_DECL, "squared", reference(K.CALL_EXPR, square), definition=True)
        assert not _walked(squared).roots.initialized

    def test_two_variables_calling_one_constexpr_function_are_no_roots(self) -> None:
        square = entity(K.FUNCTION_DECL, "square", leading=("consteval", "int"))
        first = entity(K.VAR_DECL, "first", reference(K.CALL_EXPR, square), definition=True)
        second = entity(K.VAR_DECL, "second", reference(K.CALL_EXPR, square), definition=True)
        assert not _walked(first, second).roots.initialized

    def test_a_variable_initialized_through_an_unknown_callee_is_a_root(self) -> None:
        via = entity(K.VAR_DECL, "via", reference(K.CALL_EXPR, None), definition=True)
        assert _walked(via).roots.initialized == {"c:@via"}

    def test_a_variable_initialized_without_a_call_is_no_root(self) -> None:
        literal = FakeCursor(K.INTEGER_LITERAL)
        assert not _walked(entity(K.VAR_DECL, "limit", literal, definition=True)).roots.initialized

    def test_a_variable_declaration_is_no_root(self) -> None:
        call = reference(K.CALL_EXPR, entity(K.FUNCTION_DECL, "compute"))
        assert not _walked(entity(K.VAR_DECL, "computed", call)).roots.initialized


@pytest.mark.unit
class TestReferences:
    def test_a_call_reaches_the_callee(self) -> None:
        assert _in_ping(reference(K.CALL_EXPR, PONG)).graph.edges["c:@ping"] == {"c:@pong"}

    def test_a_reference_deep_in_a_body_is_found(self) -> None:
        returned = FakeCursor(K.RETURN_STMT, children=[reference(K.DECL_REF_EXPR, PONG)])
        body = FakeCursor(K.COMPOUND_STMT, children=[returned])
        assert _in_ping(body).graph.edges["c:@ping"] == {"c:@pong"}

    def test_a_second_call_reaches_nothing_more(self) -> None:
        calls = (reference(K.CALL_EXPR, PONG), reference(K.CALL_EXPR, PONG))
        assert _in_ping(*calls).graph.edges["c:@ping"] == {"c:@pong"}

    def test_a_member_reference_reaches_the_member_and_its_class(self) -> None:
        member = reference(K.MEMBER_REF_EXPR, AREA)
        assert _in_ping(member).graph.edges["c:@ping"] == {"c:@area", "c:@Shape"}

    def test_a_global_variable_is_followed(self) -> None:
        limit = reference(K.DECL_REF_EXPR, entity(K.VAR_DECL, "kLimit"))
        assert _in_ping(limit).graph.edges["c:@ping"] == {"c:@kLimit"}

    def test_a_local_variable_is_not_followed(self) -> None:
        count = entity(K.VAR_DECL, "count")
        ping = entity(K.FUNCTION_DECL, "ping", reference(K.DECL_REF_EXPR, count))
        count.parent = ping
        assert "c:@ping" not in _walked(ping).graph.edges

    def test_a_parameter_is_not_followed(self) -> None:
        parameter = reference(K.DECL_REF_EXPR, entity(K.PARM_DECL, "n"))
        assert "c:@ping" not in _in_ping(parameter).graph.edges

    def test_a_reference_to_nothing_is_not_followed(self) -> None:
        assert "c:@ping" not in _in_ping(reference(K.TYPE_REF, None)).graph.edges


@pytest.mark.unit
class TestKindsTheBindingsDoNotList:
    def test_the_entities_after_one_at_file_scope_are_walked(self) -> None:
        ping = entity(K.FUNCTION_DECL, "ping", definition=True)
        assert "c:@ping" in _walked(unlisted(), ping).definitions

    def test_the_enumerators_beside_one_are_walked(self) -> None:
        green = entity(K.ENUM_CONSTANT_DECL, "Green", definition=True)
        assert "c:@Green" in _walked(entity(K.ENUM_DECL, "Color", unlisted(), green)).definitions

    def test_what_one_in_a_body_holds_is_searched(self) -> None:
        held = unlisted(reference(K.CALL_EXPR, PONG))
        assert _in_ping(held).graph.edges["c:@ping"] == {"c:@pong"}

    def test_a_declaration_of_one_is_not_followed(self) -> None:
        assert "c:@ping" not in _in_ping(reference(K.DECL_REF_EXPR, unlisted())).graph.edges

    def test_a_scope_of_one_is_named_by_its_spelling(self) -> None:
        inner = entity(K.FUNCTION_DECL, "inner")
        unlisted(inner, spelling="outer")
        assert qualified_name(_cursor(inner)) == "outer::inner"


@pytest.mark.unit
class TestTemplates:
    def test_a_specialization_comes_from_its_template(self) -> None:
        walker = _walker(FakeLibrary(templates={TWICE: TWICE_TEMPLATE}))
        assert walker.pattern(_cursor(TWICE)) == "c:@FT@>1#Ttwice#t0.0#"

    def test_a_template_is_its_own_pattern(self) -> None:
        walker = _walker(FakeLibrary(templates={TWICE: TWICE_TEMPLATE}))
        assert walker.pattern(_cursor(TWICE_TEMPLATE)) == "c:@FT@>1#Ttwice#t0.0#"

    def test_a_member_of_an_instantiation_comes_from_the_template(self) -> None:
        walker = _walker(FakeLibrary(templates={BOX_OF_INT: BOX}))
        assert walker.pattern(_cursor(GET)) == "c:@ST>1#T@Box@F@get#"

    def test_a_member_of_an_instance_of_a_redeclared_template_comes_from_it(self) -> None:
        walker = _walker(FakeLibrary(templates={BOX_OF_INT: REDECLARED_BOX}))
        assert walker.pattern(_cursor(GET)) == "c:@ST>1#T@Box@F@get#"

    def test_an_instance_named_before_its_template_is_defined_comes_from_it(self) -> None:
        walker = _walker(FakeLibrary(templates={EARLY_BOX_OF_INT: REDECLARED_BOX}))
        assert walker.pattern(_cursor(EARLY_BOX_OF_INT)) == "c:@ST>1#T@Box"

    def test_an_explicit_specialization_is_its_own_pattern(self) -> None:
        walker = _walker(FakeLibrary(templates={HOLDER_OF_INT: HOLDER}))
        assert walker.pattern(_cursor(HOLDER_OF_INT)) == "c:@S@Holder>#I"

    def test_the_targets_of_a_specialization_hold_its_template(self) -> None:
        walker = _walker(FakeLibrary(templates={TWICE: TWICE_TEMPLATE}))
        assert walker.targets(_cursor(TWICE)) == ("c:@F@twice<#I>#I#", "c:@FT@>1#Ttwice#t0.0#")

    def test_the_targets_of_a_member_hold_its_class(self) -> None:
        assert _walker().targets(_cursor(AREA)) == ("c:@Shape", "c:@area")


@pytest.mark.unit
class TestDependentNames:
    def test_an_overloaded_name_falls_back_on_its_spelling(self) -> None:
        overloaded = reference(K.OVERLOADED_DECL_REF, None, spelling="convert")
        assert _in_ping(overloaded).graph.fallbacks == {"c:@ping": {"convert"}}

    def test_an_unresolved_member_falls_back_on_its_name(self) -> None:
        member = reference(K.MEMBER_REF_EXPR, None, tokens=("t", ".", "frob"))
        assert _in_ping(member).graph.fallbacks == {"c:@ping": {"frob"}}

    def test_a_resolved_member_does_not_fall_back(self) -> None:
        member = reference(K.MEMBER_REF_EXPR, AREA, tokens=("s", ".", "area"))
        assert not _in_ping(member).graph.fallbacks

    def test_an_unresolved_bare_name_does_not_fall_back(self) -> None:
        bare = reference(K.DECL_REF_EXPR, None, tokens=("produce",))
        assert not _in_ping(bare).graph.fallbacks

    def test_a_dependent_subscript_falls_back_on_its_operator(self) -> None:
        subscript = reference(K.ARRAY_SUBSCRIPT_EXPR, None, types=DEPENDENT)
        assert _in_ping(subscript).graph.fallbacks == {"c:@ping": {"operator[]"}}

    def test_a_dependent_call_of_an_object_falls_back_on_its_operator(self) -> None:
        call = reference(K.CALL_EXPR, entity(K.PARM_DECL, "functor"), types=DEPENDENT)
        assert _in_ping(call).graph.fallbacks == {"c:@ping": {"operator()"}}

    def test_a_dependent_call_of_a_function_does_not_fall_back(self) -> None:
        assert not _in_ping(reference(K.CALL_EXPR, PONG, types=DEPENDENT)).graph.fallbacks

    def test_a_dependent_operator_falls_back_on_the_name_libclang_gives(self) -> None:
        plus = reference(K.BINARY_OPERATOR, None, types=DEPENDENT)
        library = FakeLibrary(operators={plus: "operator+"})
        assert _in_ping(plus, library=library).graph.fallbacks == {"c:@ping": {"operator+"}}

    def test_an_operator_libclang_cannot_name_does_not_fall_back(self) -> None:
        assert not _in_ping(reference(K.BINARY_OPERATOR, None, types=DEPENDENT)).graph.fallbacks

    def test_an_operator_on_a_type_they_do_not_list_does_not_fall_back(self) -> None:
        plus = reference(K.BINARY_OPERATOR, None, types=UNLISTED_TYPE)
        library = FakeLibrary(operators={plus: "operator+"})
        assert not _in_ping(plus, library=library).graph.fallbacks

    def test_an_operator_on_a_type_they_do_not_list_is_searched(self) -> None:
        plus = reference(K.BINARY_OPERATOR, None, reference(K.CALL_EXPR, PONG), types=UNLISTED_TYPE)
        assert _in_ping(plus).graph.edges["c:@ping"] == {"c:@pong"}

    def test_an_operator_on_known_types_does_not_fall_back(self) -> None:
        plus = reference(K.BINARY_OPERATOR, None)
        library = FakeLibrary(operators={plus: "operator+"})
        assert not _in_ping(plus, library=library).graph.fallbacks

    def test_a_fallback_inside_the_trees_is_a_site(self) -> None:
        at = FakeLocation(SOURCE, 4, 9)
        overloaded = reference(K.OVERLOADED_DECL_REF, None, spelling="convert", at=at)
        assert _in_ping(overloaded).sites == {Site(SOURCE, 4, 9, "convert")}

    def test_a_fallback_outside_the_trees_is_no_site(self) -> None:
        at = FakeLocation(OUTSIDE)
        overloaded = reference(K.OVERLOADED_DECL_REF, None, spelling="convert", at=at)
        assert not _in_ping(overloaded).sites


@pytest.mark.unit
class TestRangeFor:
    def test_reaches_begin_and_end(self) -> None:
        reached = _looping_over(FakeType(declaration=VECTOR)).graph.edges["c:@ping"]
        assert {"c:@begin", "c:@end"} <= reached

    def test_reaches_what_the_iterator_from_begin_needs(self) -> None:
        reached = _looping_over(FakeType(declaration=VECTOR)).graph.edges["c:@ping"]
        assert {"c:@operator!=", "c:@operator*", "c:@operator++"} <= reached

    def test_a_class_without_begin_falls_back_on_the_names_a_loop_needs(self) -> None:
        bag = FakeType(declaration=entity(K.CLASS_DECL, "Bag"))
        assert _looping_over(bag).graph.fallbacks == {"c:@ping": RANGE_FALLBACKS}

    def test_a_dependent_range_falls_back_on_the_names_a_loop_needs(self) -> None:
        dependent = FakeType(TK.DEPENDENT)
        assert _looping_over(dependent).graph.fallbacks == {"c:@ping": RANGE_FALLBACKS}

    def test_an_array_neither_reaches_nor_falls_back(self) -> None:
        assert not _looping_over(FakeType(TK.CONSTANTARRAY)).graph.fallbacks

    def test_a_range_of_a_type_they_do_not_list_does_not_fall_back(self) -> None:
        assert not _looping_over(FakeType(None)).graph.fallbacks

    def test_an_instantiation_reaches_the_members_of_its_template(self) -> None:
        assert "c:@begin" in _looping_over_an_instance_of(VECTOR).graph.edges["c:@ping"]

    def test_a_redeclared_template_reaches_the_members_of_its_definition(self) -> None:
        looped = _looping_over_an_instance_of(REDECLARED_VECTOR)
        assert "c:@begin" in looped.graph.edges["c:@ping"]

    def test_a_redeclared_template_does_not_fall_back(self) -> None:
        assert not _looping_over_an_instance_of(REDECLARED_VECTOR).graph.fallbacks


@pytest.mark.unit
class TestStructuredBindings:
    def test_reaches_each_data_member_it_binds(self) -> None:
        assert BOUND <= _binding(FakeType(declaration=ENTRY)).graph.edges["c:@ping"]

    def test_does_not_reach_a_member_function_of_the_class(self) -> None:
        assert "c:@valid" not in _binding(FakeType(declaration=ENTRY)).graph.edges["c:@ping"]

    def test_reaches_the_data_members_of_a_base(self) -> None:
        reached = _binding(FakeType(declaration=SPAN)).graph.edges["c:@ping"]
        assert {"c:@low", "c:@high"} <= reached

    def test_a_base_that_leads_back_to_its_class_is_searched_once(self) -> None:
        chain = entity(K.STRUCT_DECL, "Chain", entity(K.FIELD_DECL, "link"))
        back = FakeTypes(type=FakeType(declaration=chain))
        chain.children.append(reference(K.CXX_BASE_SPECIFIER, None, types=back))
        assert "c:@link" in _binding(FakeType(declaration=chain)).graph.edges["c:@ping"]

    def test_an_attribute_ahead_of_the_bindings_hides_nothing(self) -> None:
        attribute = FakeCursor(K.UNEXPOSED_ATTR)
        assert BOUND <= _binding(FakeType(declaration=ENTRY), attribute).graph.edges["c:@ping"]

    def test_a_binding_to_an_array_reaches_nothing(self) -> None:
        assert "c:@ping" not in _binding(FakeType(TK.CONSTANTARRAY)).graph.edges

    def test_an_unexposed_declaration_with_no_bindings_reaches_nothing(self) -> None:
        held = reference(K.UNEXPOSED_EXPR, None, types=FakeTypes(type=FakeType(declaration=ENTRY)))
        unexposed = FakeCursor(K.UNEXPOSED_DECL, children=[held])
        assert "c:@ping" not in _in_ping(unexposed).graph.edges


@pytest.mark.unit
class TestGuardMembers:
    def test_a_member_whose_default_constructor_is_written_is_reached(self) -> None:
        built = entity(K.CONSTRUCTOR, "LocalNameFrame", methods=WRITTEN_DEFAULT)
        assert _holding(_guard(built)).graph.edges["c:@FrameGuard"] == {"c:@member0"}

    def test_a_member_whose_destructor_is_written_is_reached(self) -> None:
        torn_down = entity(K.DESTRUCTOR, "~LocalNameFrame")
        assert _holding(_guard(torn_down)).graph.edges["c:@FrameGuard"] == {"c:@member0"}

    def test_a_second_member_of_one_guard_is_reached_too(self) -> None:
        guard = _guard(entity(K.DESTRUCTOR, "~LocalNameFrame"))
        reached = _holding(guard, guard).graph.edges["c:@FrameGuard"]
        assert reached == {"c:@member0", "c:@member1"}

    def test_a_member_whose_default_constructor_is_defaulted_is_not_reached(self) -> None:
        built = entity(K.CONSTRUCTOR, "Plain", methods=DEFAULTED_DEFAULT)
        assert "c:@FrameGuard" not in _holding(_guard(built)).graph.edges

    def test_a_member_whose_destructor_is_defaulted_is_not_reached(self) -> None:
        torn_down = entity(K.DESTRUCTOR, "~Plain", methods=Methods(defaulted=True))
        assert "c:@FrameGuard" not in _holding(_guard(torn_down)).graph.edges

    def test_a_constructor_that_takes_an_argument_does_not_make_a_guard(self) -> None:
        built = entity(K.CONSTRUCTOR, "Plain")
        assert "c:@FrameGuard" not in _holding(_guard(built)).graph.edges

    def test_a_member_function_does_not_make_a_guard(self) -> None:
        assert "c:@FrameGuard" not in _holding(_guard(entity(K.CXX_METHOD, "push"))).graph.edges

    def test_a_guard_outside_the_trees_is_reached(self) -> None:
        guard = _guard(entity(K.DESTRUCTOR, "~LocalNameFrame"), at=FakeLocation(OUTSIDE))
        assert _holding(guard).graph.edges["c:@FrameGuard"] == {"c:@member0"}

    def test_a_guard_from_a_system_header_is_not_reached(self) -> None:
        at = FakeLocation(OUTSIDE, is_in_system_header=True)
        guard = _guard(entity(K.DESTRUCTOR, "~LocalNameFrame"), at=at)
        assert "c:@FrameGuard" not in _holding(guard).graph.edges

    def test_a_guard_from_a_system_header_in_the_trees_is_reached(self) -> None:
        at = FakeLocation(HEADER, is_in_system_header=True)
        guard = _guard(entity(K.DESTRUCTOR, "~LocalNameFrame"), at=at)
        assert _holding(guard).graph.edges["c:@FrameGuard"] == {"c:@member0"}

    def test_a_member_of_no_class_type_is_not_reached(self) -> None:
        assert "c:@FrameGuard" not in _holding(None).graph.edges


@pytest.mark.unit
class TestCoroutines:
    def test_reaches_its_promise_type(self) -> None:
        assert "c:@promise_type" in _coroutine_returning(TASK).graph.edges["c:@tick"]

    def test_reaches_each_member_of_its_promise(self) -> None:
        reached = _coroutine_returning(TASK).graph.edges["c:@tick"]
        assert {"c:@get_return_object", "c:@initial_suspend"} <= reached

    def test_reaches_the_awaiter_a_promise_member_returns(self) -> None:
        assert AWAITED <= _coroutine_returning(TASK).graph.edges["c:@tick"]

    def test_reaches_a_promise_named_through_an_alias(self) -> None:
        assert "c:@return_void" in _coroutine_returning(ALIAS_TASK).graph.edges["c:@tick"]

    def test_with_no_promise_type_falls_back_on_the_traits(self) -> None:
        fallbacks = _coroutine_returning(None).graph.fallbacks
        assert fallbacks == {"c:@tick": {"coroutine_traits", "promise_type"}}

    def test_a_body_not_ending_in_a_coroutine_body_is_no_coroutine(self) -> None:
        tick = entity(K.FUNCTION_DECL, "tick", FakeCursor(K.COMPOUND_STMT))
        assert not _walked(tick).graph.fallbacks
