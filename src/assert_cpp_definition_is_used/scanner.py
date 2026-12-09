from __future__ import annotations

import ctypes
import fnmatch
import inspect
import json
import os
import shlex
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from multiprocessing import get_context
from time import monotonic, perf_counter
from typing import TYPE_CHECKING, Any

from . import bindings

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence
    from concurrent.futures import Executor, Future
    from types import ModuleType

    from clang.cindex import Cursor, Index, SourceLocation, SourceRange, Type

FUNCTION_KINDS = frozenset(
    {
        "CONSTRUCTOR",
        "CONVERSION_FUNCTION",
        "CXX_METHOD",
        "DESTRUCTOR",
        "FUNCTION_DECL",
        "FUNCTION_TEMPLATE",
    }
)
CLASS_KINDS = frozenset(
    {
        "CLASS_DECL",
        "CLASS_TEMPLATE",
        "CLASS_TEMPLATE_PARTIAL_SPECIALIZATION",
        "STRUCT_DECL",
        "UNION_DECL",
    }
)
ENTITY_KINDS = FUNCTION_KINDS | CLASS_KINDS | {
    "ENUM_CONSTANT_DECL",
    "ENUM_DECL",
    "FIELD_DECL",
    "TYPE_ALIAS_DECL",
    "TYPE_ALIAS_TEMPLATE_DECL",
    "TYPEDEF_DECL",
    "VAR_DECL",
}
SCOPED_KINDS = CLASS_KINDS | {"ENUM_DECL"}
SCOPE_KINDS = frozenset({"FRIEND_DECL", "LINKAGE_SPEC", "NAMESPACE", "UNEXPOSED_DECL"})
REFERENCE_KINDS = frozenset(
    {
        "CALL_EXPR",
        "DECL_REF_EXPR",
        "MEMBER_REF",
        "MEMBER_REF_EXPR",
        "TEMPLATE_REF",
        "TYPE_REF",
        "VARIABLE_REF",
    }
)
OBJECT_KINDS = frozenset({"FIELD_DECL", "PARM_DECL", "VAR_DECL"})
OPERATOR_KINDS = frozenset(
    {
        "ARRAY_SUBSCRIPT_EXPR",
        "BINARY_OPERATOR",
        "CALL_EXPR",
        "COMPOUND_ASSIGNMENT_OPERATOR",
        "UNARY_OPERATOR",
    }
)
UNRESOLVED_KINDS = frozenset({"DECL_REF_EXPR", "MEMBER_REF_EXPR"})
DEPENDENT_TYPES = frozenset({"DEPENDENT", "UNEXPOSED"})

LABELS = {
    "CLASS_DECL": "class",
    "CLASS_TEMPLATE": "class template",
    "CLASS_TEMPLATE_PARTIAL_SPECIALIZATION": "class template partial specialization",
    "CONSTRUCTOR": "constructor",
    "CONVERSION_FUNCTION": "conversion function",
    "CXX_METHOD": "member function",
    "DESTRUCTOR": "destructor",
    "ENUM_CONSTANT_DECL": "enumerator",
    "ENUM_DECL": "enumeration",
    "FIELD_DECL": "data member",
    "FUNCTION_DECL": "function",
    "FUNCTION_TEMPLATE": "function template",
    "STRUCT_DECL": "struct",
    "TYPE_ALIAS_DECL": "type alias",
    "TYPE_ALIAS_TEMPLATE_DECL": "alias template",
    "TYPEDEF_DECL": "type alias",
    "UNION_DECL": "union",
    "VAR_DECL": "variable",
}
MEMBER_LABELS = {
    "FUNCTION_TEMPLATE": "member function template",
    "VAR_DECL": "static data member",
}

BINARY_OPERATORS = {
    2: "->*",
    3: "*",
    4: "/",
    5: "%",
    6: "+",
    7: "-",
    8: "<<",
    9: ">>",
    10: "<=>",
    11: "<",
    12: ">",
    13: "<=",
    14: ">=",
    15: "==",
    16: "!=",
    17: "&",
    18: "^",
    19: "|",
    20: "&&",
    21: "||",
    22: "=",
    23: "*=",
    24: "/=",
    25: "%=",
    26: "+=",
    27: "-=",
    28: "<<=",
    29: ">>=",
    30: "&=",
    31: "^=",
    32: "|=",
    33: ",",
}
UNARY_OPERATORS = {
    1: "++",
    2: "--",
    3: "++",
    4: "--",
    5: "&",
    6: "*",
    7: "+",
    8: "-",
    9: "~",
    10: "!",
    14: " co_await",
}

RANGE_MEMBERS = ("begin", "end")
ITERATOR_MEMBERS = ("operator!=", "operator*", "operator++", "operator==")
PROMISE_MEMBERS = (
    "final_suspend",
    "get_return_object",
    "initial_suspend",
    "return_value",
    "return_void",
    "unhandled_exception",
    "await_transform",
    "yield_value",
)
AWAITER_MEMBERS = ("await_ready", "await_resume", "await_suspend")
TRAITS_NAMES = ("coroutine_traits", "promise_type")
CONSTEXPR_KEYWORDS = frozenset({"consteval", "constexpr"})
SEPARATORS = frozenset({"->", ".", "::"})
ANGLES = {"<": 1, ">": -1, ">>": -2}
OUTPUT_FLAGS = frozenset({"-MF", "-MQ", "-MT", "-o"})
DROPPED_FLAGS = frozenset({"-MD", "-MMD", "-c"})
GLOBAL_PREFIX = "c:@"
HEARTBEAT = 30.0
ERROR = 3


class ScanError(Exception):
    pass


@dataclass(frozen=True)
class Definition:
    path: str
    line: int
    column: int
    kind: str
    name: str


@dataclass(frozen=True)
class Site:
    path: str
    line: int
    column: int
    name: str


@dataclass(frozen=True)
class Unit:
    path: str
    arguments: tuple[str, ...]


@dataclass(frozen=True)
class Request:
    libclang: str
    bindings: str
    trees: tuple[str, ...]
    root_names: tuple[str, ...]
    root_headers: tuple[str, ...]
    exclude: tuple[str, ...]


def _merge_sets(into: dict[str, set[str]], other: dict[str, set[str]]) -> None:
    for key, values in other.items():
        into.setdefault(key, set()).update(values)


@dataclass
class Graph:
    edges: dict[str, set[str]] = field(default_factory=dict)
    fallbacks: dict[str, set[str]] = field(default_factory=dict)
    names: dict[str, set[str]] = field(default_factory=dict)

    def link(self, owner: str, targets: Iterable[str]) -> None:
        self.edges.setdefault(owner, set()).update(targets)

    def merge(self, other: Graph) -> None:
        _merge_sets(self.edges, other.edges)
        _merge_sets(self.fallbacks, other.fallbacks)
        _merge_sets(self.names, other.names)

    def _targets(self, key: str) -> set[str]:
        targets = set(self.edges.get(key, ()))
        for name in self.fallbacks.get(key, ()):
            targets.update(self.names.get(name, ()))
        return targets

    def reach(self, starts: Iterable[str]) -> set[str]:
        reached = set(starts)
        pending = list(reached)
        while pending:
            fresh = self._targets(pending.pop()) - reached
            reached.update(fresh)
            pending.extend(fresh)
        return reached


@dataclass
class Roots:
    initialized: set[str] = field(default_factory=set)
    named: dict[str, set[str]] = field(default_factory=dict)
    declared: dict[str, set[str]] = field(default_factory=dict)

    def merge(self, other: Roots) -> None:
        self.initialized.update(other.initialized)
        _merge_sets(self.named, other.named)
        _merge_sets(self.declared, other.declared)

    def keys(self) -> set[str]:
        keys = set(self.initialized)
        for found in (*self.named.values(), *self.declared.values()):
            keys.update(found)
        return keys


@dataclass
class Scan:
    definitions: dict[str, Definition] = field(default_factory=dict)
    graph: Graph = field(default_factory=Graph)
    roots: Roots = field(default_factory=Roots)
    sites: set[Site] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)

    def merge(self, other: Scan) -> None:
        for key, definition in other.definitions.items():
            self.definitions.setdefault(key, definition)
        self.graph.merge(other.graph)
        self.roots.merge(other.roots)
        self.sites.update(other.sites)
        self.errors.extend(other.errors)

    def dead(self) -> list[Definition]:
        reached = self.graph.reach(self.roots.keys())
        found = (d for key, d in self.definitions.items() if key not in reached)
        return sorted(found, key=lambda d: (d.path, d.line, d.column, d.name))


@dataclass(frozen=True)
class Outcome:
    scan: Scan
    parsing: float = 0.0
    walking: float = 0.0


class Progress:
    def started(self, number: int, unit: Unit) -> None:
        pass

    def finished(self, number: int, unit: Unit, outcome: Outcome) -> None:
        pass

    def waiting(self, number: int, unit: Unit, seconds: float) -> None:
        pass


def _kind(item: Cursor | Type) -> str:
    try:
        return item.kind.name
    except ValueError:
        return ""


def _function(
    handle: ctypes.CDLL, name: str, restype: type[Any], argtype: type[Any]
) -> Callable[[Cursor], Any]:
    return ctypes.CFUNCTYPE(restype, argtype)((name, handle))


class Library:
    def __init__(self, path: str, cindex: ModuleType) -> None:
        handle = ctypes.CDLL(path)
        cursor = cindex.Cursor
        self.failure: type[Exception] = cindex.TranslationUnitLoadError
        self.between: Callable[[SourceLocation, SourceLocation], SourceRange] = (
            cindex.SourceRange.from_locations
        )
        self._specialized = _function(
            handle, "clang_getSpecializedCursorTemplate", cursor, cursor
        )
        self._binary = _function(handle, "clang_getCursorBinaryOperatorKind", ctypes.c_int, cursor)
        self._unary = _function(handle, "clang_getCursorUnaryOperatorKind", ctypes.c_int, cursor)
        self._from_result: Callable[..., Cursor | None] = cursor.from_result
        self._two_arguments = len(inspect.signature(self._from_result).parameters) == 2

    def specialized(self, cursor: Cursor) -> Cursor | None:
        found = self._specialized(cursor)
        if self._two_arguments:
            rest: tuple[object, ...] = (cursor,)
        else:
            rest = (self._specialized, (cursor,))
        return self._from_result(found, *rest)

    def operator(self, cursor: Cursor) -> str | None:
        if _kind(cursor) == "UNARY_OPERATOR":
            spelling = UNARY_OPERATORS.get(int(self._unary(cursor)))
        else:
            spelling = BINARY_OPERATORS.get(int(self._binary(cursor)))
        return None if spelling is None else f"operator{spelling}"


def _open(path: str, cindex: ModuleType) -> Library:
    try:
        library = Library(path, cindex)
    except (OSError, AttributeError) as error:
        raise ScanError(f"Cannot use {path} as libclang: {error}") from error
    cindex.Config.library_file = path
    cindex.Config.compatibility_check = False
    return library


def load(requested: str | None) -> tuple[str, str]:
    folder = bindings.find(requested)
    if folder is None:
        where = f"beside {requested} or " if requested else ""
        raise ScanError(
            f"Cannot find clang's Python bindings {where}on the Python path: install "
            "the ones that ship with the LLVM of the libclang, and name it with --libclang"
        )
    cindex = bindings.use(folder)
    path: str = requested or cindex.Config().get_filename()
    _open(path, cindex)
    return path, folder


def within(path: str, trees: Iterable[str]) -> bool:
    return any(path == tree or path.startswith(tree + os.sep) for tree in trees)


def display(path: str) -> str:
    relative = os.path.relpath(path, os.path.realpath(os.getcwd()))
    return path if relative.startswith(os.pardir) else relative


def excluded(path: str, patterns: Iterable[str]) -> bool:
    shown = display(path)
    base = os.path.basename(path)
    return any(fnmatch.fnmatch(shown, p) or fnmatch.fnmatch(base, p) for p in patterns)


def _resolve(directory: str, name: str) -> str:
    return os.path.realpath(os.path.join(directory, name))


def libclang_arguments(arguments: Sequence[str], directory: str, path: str) -> tuple[str, ...]:
    kept: list[str] = []
    skip = False
    for argument in arguments[1:]:
        if skip:
            skip = False
        elif argument in OUTPUT_FLAGS:
            skip = True
        elif argument in DROPPED_FLAGS:
            continue
        elif argument.startswith("-") or _resolve(directory, argument) != path:
            kept.append(argument)
    return (*kept, f"-working-directory={directory}", "-w")


def _unit(entry: dict[str, object]) -> Unit:
    directory = str(entry["directory"])
    path = _resolve(directory, str(entry["file"]))
    listed = entry.get("arguments")
    if isinstance(listed, list):
        arguments = [str(argument) for argument in listed]
    else:
        arguments = shlex.split(str(entry["command"]))
    return Unit(path=path, arguments=libclang_arguments(arguments, directory, path))


def read_json(path: str) -> Any:
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as error:
        raise ScanError(f"Cannot read {path}: {error}") from error


def read_units(build_dir: str, sources: Sequence[str], exclude: Sequence[str]) -> list[Unit]:
    database = os.path.join(build_dir, "compile_commands.json")
    entries = read_json(database)
    try:
        units = [_unit(entry) for entry in entries]
    except (KeyError, TypeError) as error:
        raise ScanError(f"{database} holds a malformed entry: {error!r}") from error
    chosen: dict[str, Unit] = {}
    for unit in units:
        if within(unit.path, sources) and not excluded(unit.path, exclude):
            chosen.setdefault(unit.path, unit)
    return [chosen[path] for path in sorted(chosen)]


def unresolved_name(spellings: Sequence[str]) -> str | None:
    depth = 0
    after: int | None = None
    for index, spelling in enumerate(spellings):
        depth += ANGLES.get(spelling, 0)
        if depth == 0 and spelling in SEPARATORS:
            after = index + 1
    if after is None:
        return None
    following = [s for s in spellings[after:] if s != "template"]
    return following[0] if following and following[0].isidentifier() else None


@dataclass
class Caches:
    seen: set[tuple[str, str, int, int]] = field(default_factory=set)
    targets: dict[str, tuple[str, ...]] = field(default_factory=dict)
    constexpr: dict[str, bool] = field(default_factory=dict)
    paths: dict[str, str] = field(default_factory=dict)
    reported: dict[str, bool] = field(default_factory=dict)
    guards: dict[str, bool] = field(default_factory=dict)


def _anonymous(spelling: str) -> bool:
    return not spelling or spelling.startswith("(")


def _scope_name(cursor: Cursor) -> str | None:
    if _kind(cursor) == "NAMESPACE":
        return cursor.spelling or "(anonymous namespace)"
    return None if _anonymous(cursor.spelling) else cursor.spelling


def qualified_name(cursor: Cursor) -> str:
    parts = [cursor.spelling]
    parent = cursor.semantic_parent
    while _kind(parent) != "TRANSLATION_UNIT":
        name = _scope_name(parent)
        if name is not None:
            parts.append(name)
        parent = parent.semantic_parent
    return "::".join(reversed(parts))


def _constructs(cursor: Cursor) -> bool:
    kind = _kind(cursor)
    if kind in ("CONSTRUCTOR", "DESTRUCTOR"):
        return True
    if kind == "FUNCTION_TEMPLATE":
        return cursor.spelling.partition("<")[0] == cursor.semantic_parent.spelling
    return kind in FUNCTION_KINDS and cursor.is_virtual_method()


def _runs_code(cursor: Cursor) -> bool:
    kind = _kind(cursor)
    built = kind == "DESTRUCTOR" or (kind == "CONSTRUCTOR" and cursor.is_default_constructor())
    return built and not cursor.is_default_method()


class Walker:
    def __init__(self, request: Request, library: Library) -> None:
        self.request = request
        self.library = library
        self.scan = Scan()
        self.caches = Caches()
        self.leaves = frozenset(name.rsplit("::", 1)[-1] for name in request.root_names)

    def scan_unit(self, index: Index, unit: Unit) -> Outcome:
        self.scan = Scan()
        began = perf_counter()
        try:
            translation_unit = index.parse(unit.path, args=list(unit.arguments))
        except self.library.failure as error:
            self.scan.errors.append(f"{display(unit.path)}: cannot parse: {error}")
            return Outcome(self.scan, perf_counter() - began)
        parsed = perf_counter()
        failures = [d for d in translation_unit.diagnostics if d.severity >= ERROR]
        for diagnostic in failures:
            location = diagnostic.location
            file = location.file
            where = display(self._file(str(file))) if file else display(unit.path)
            line, column = location.line, location.column
            self.scan.errors.append(f"{where}:{line}:{column}: {diagnostic.spelling}")
        if not failures:
            try:
                self._scope(translation_unit.cursor, None)
            except Exception as error:
                cause = f"{type(error).__name__}: {error}"
                raise ScanError(f"{display(unit.path)}: cannot walk: {cause}") from error
        return Outcome(self.scan, parsed - began, perf_counter() - parsed)

    def targets(self, referenced: Cursor) -> tuple[str, ...]:
        cache = self._key(referenced, referenced.get_usr())
        found = self.caches.targets.get(cache)
        if found is None:
            keys = {cache, self._key(referenced, self.pattern(referenced))}
            parent = referenced.semantic_parent
            if _kind(parent) in CLASS_KINDS:
                keys.add(self._key(parent, self.pattern(parent)))
            found = tuple(sorted(keys))
            self.caches.targets[cache] = found
        return found

    def pattern(self, cursor: Cursor) -> str:
        template = self._template(cursor)
        if template is not None:
            return self.pattern(template)
        usr = cursor.get_usr()
        parent = cursor.semantic_parent
        if _kind(parent) not in CLASS_KINDS:
            return usr
        parent_usr = parent.get_usr()
        parent_pattern = self.pattern(parent)
        if parent_pattern != parent_usr and usr.startswith(parent_usr):
            return parent_pattern + usr[len(parent_usr) :]
        return usr

    def _template(self, cursor: Cursor) -> Cursor | None:
        template = self.library.specialized(cursor)
        if template is None or _kind(cursor) not in CLASS_KINDS:
            return template
        defined = template.get_definition() or template
        return defined if cursor.location in (template.location, defined.location) else None

    def _file(self, name: str) -> str:
        path = self.caches.paths.get(name)
        if path is None:
            path = os.path.realpath(name) if name else ""
            self.caches.paths[name] = path
        return path

    def _path(self, cursor: Cursor) -> str:
        file = cursor.location.file
        return self._file(str(file) if file else "")

    def _key(self, cursor: Cursor, usr: str) -> str:
        if usr.startswith(GLOBAL_PREFIX):
            return usr
        return f"{usr}@{self._path(cursor.canonical)}"

    def _reported(self, path: str) -> bool:
        known = self.caches.reported.get(path)
        if known is None:
            known = within(path, self.request.trees) and not excluded(path, self.request.exclude)
            self.caches.reported[path] = known
        return known

    def _scope(self, cursor: Cursor, owner: str | None) -> None:
        for child in cursor.get_children():
            kind = _kind(child)
            if kind in SCOPE_KINDS:
                self._scope(child, None)
            elif kind in ENTITY_KINDS:
                self._entity(child, owner)
            elif owner is not None:
                self._references(child, owner)

    def _entity(self, cursor: Cursor, enclosing: str | None) -> None:
        usr = cursor.get_usr()
        if not usr:
            return
        key = self._key(cursor, usr)
        path = self._path(cursor)
        location = cursor.location
        seen = (key, path, location.line, location.column)
        if seen in self.caches.seen:
            return
        self.caches.seen.add(seen)
        self._register(cursor, key, path, enclosing)
        if _kind(cursor) in SCOPED_KINDS:
            self._scope(cursor, key)
        else:
            self._body(cursor, key)

    def _register(self, cursor: Cursor, key: str, path: str, enclosing: str | None) -> None:
        spelling = cursor.spelling
        kind = _kind(cursor)
        self.scan.graph.names.setdefault(spelling, set()).add(key)
        if kind in FUNCTION_KINDS:
            self._root(cursor, key, path)
        if enclosing is not None:
            self.scan.graph.link(key, (enclosing,))
            if _constructs(cursor) or self._guards(cursor):
                self.scan.graph.link(enclosing, (key,))
        if cursor.is_definition() and not _anonymous(spelling) and self._reported(path):
            labels = MEMBER_LABELS if _kind(cursor.semantic_parent) in CLASS_KINDS else LABELS
            location = cursor.location
            self.scan.definitions.setdefault(
                key,
                Definition(
                    path=path,
                    line=location.line,
                    column=location.column,
                    kind=labels.get(kind, LABELS[kind]),
                    name=qualified_name(cursor),
                ),
            )

    def _guards(self, member: Cursor) -> bool:
        if _kind(member) != "FIELD_DECL":
            return False
        holder = self._class_of(member.type)
        if holder is None or not within(self._path(holder), self.request.trees):
            return False
        key = self._key(holder, holder.get_usr())
        known = self.caches.guards.get(key)
        if known is None:
            known = any(_runs_code(child) for child in holder.get_children())
            self.caches.guards[key] = known
        return known

    def _root(self, cursor: Cursor, key: str, path: str) -> None:
        if cursor.spelling in self.leaves:
            name = qualified_name(cursor)
            if name in self.request.root_names:
                self.scan.roots.named.setdefault(name, set()).add(key)
        if path in self.request.root_headers:
            self.scan.roots.declared.setdefault(path, set()).add(key)

    def _body(self, cursor: Cursor, key: str) -> None:
        children = list(cursor.get_children())
        for child in children:
            self._references(child, key)
        kind = _kind(cursor)
        if kind == "VAR_DECL" and cursor.is_definition() and self._initializes(cursor):
            self.scan.roots.initialized.add(key)
        if kind in FUNCTION_KINDS and children and _kind(children[-1]) == "UNEXPOSED_STMT":
            self._coroutine(cursor, key)

    def _references(self, cursor: Cursor, owner: str) -> None:
        pending = [cursor]
        while pending:
            node = pending.pop()
            self._reference(node, _kind(node), owner)
            pending.extend(node.get_children())

    def _reference(self, node: Cursor, kind: str, owner: str) -> None:
        if kind == "CXX_FOR_RANGE_STMT":
            self._range(node, owner)
        elif kind == "UNEXPOSED_DECL":
            self._decomposition(node, owner)
        name = self._dependent_name(node, kind)
        if name is not None:
            self._fall_back(node, owner, (name,))
        elif kind in REFERENCE_KINDS:
            referenced = node.referenced
            if _followed(referenced):
                self.scan.graph.link(owner, self.targets(referenced))

    def _dependent_name(self, node: Cursor, kind: str) -> str | None:
        if kind == "OVERLOADED_DECL_REF":
            return node.spelling or None
        if kind in UNRESOLVED_KINDS:
            if node.referenced is not None:
                return None
            return unresolved_name([token.spelling for token in node.get_tokens()])
        if kind in OPERATOR_KINDS and _kind(node.type) == "DEPENDENT":
            return self._dependent_operator(node, kind)
        return None

    def _dependent_operator(self, node: Cursor, kind: str) -> str | None:
        if kind == "ARRAY_SUBSCRIPT_EXPR":
            return "operator[]"
        if kind == "CALL_EXPR":
            callee = node.referenced
            return "operator()" if callee is not None and _kind(callee) in OBJECT_KINDS else None
        return self.library.operator(node)

    def _fall_back(self, node: Cursor, owner: str, names: Iterable[str]) -> None:
        listed = tuple(names)
        self.scan.graph.fallbacks.setdefault(owner, set()).update(listed)
        path = self._path(node)
        if within(path, self.request.trees):
            location = node.location
            line, column = location.line, location.column
            self.scan.sites.update(Site(path, line, column, name) for name in listed)

    def _origin(self, cursor: Cursor) -> Cursor:
        template = self._template(cursor)
        while template is not None:
            cursor = template
            template = self._template(cursor)
        return cursor

    def _class_of(self, of: Type) -> Cursor | None:
        declaration = of.get_canonical().get_declaration()
        if declaration is None or _kind(declaration) not in CLASS_KINDS:
            return None
        return self._origin(declaration)

    def _link_members(
        self, owner: str, holder: Cursor | None, names: Sequence[str]
    ) -> list[Cursor]:
        members = [] if holder is None else _members(holder, names)
        for member in members:
            self.scan.graph.link(owner, self.targets(member))
        return members

    def _range(self, node: Cursor, owner: str) -> None:
        range_type = list(node.get_children())[-2].type
        container = self._class_of(range_type)
        begins = self._link_members(owner, container, RANGE_MEMBERS)
        dependent = _kind(range_type.get_canonical()) in DEPENDENT_TYPES
        if not begins and (container is not None or dependent):
            self._fall_back(node, owner, (*RANGE_MEMBERS, *ITERATOR_MEMBERS))
        for begin in begins:
            self._link_members(owner, self._class_of(begin.result_type), ITERATOR_MEMBERS)

    def _decomposition(self, node: Cursor, owner: str) -> None:
        children = list(node.get_children())
        if any(_kind(child) == "UNEXPOSED_DECL" for child in children):
            for member in self._fields(self._class_of(children[-1].type), set()):
                self.scan.graph.link(owner, self.targets(member))

    def _fields(self, holder: Cursor | None, seen: set[str]) -> list[Cursor]:
        if holder is None or holder.get_usr() in seen:
            return []
        seen.add(holder.get_usr())
        found: list[Cursor] = []
        for child in holder.get_children():
            kind = _kind(child)
            if kind == "FIELD_DECL":
                found.append(child)
            elif kind == "CXX_BASE_SPECIFIER":
                found.extend(self._fields(self._class_of(child.type), seen))
        return found

    def _coroutine(self, function: Cursor, key: str) -> None:
        returned = self._class_of(function.result_type)
        members = self._link_members(key, returned, ("promise_type",))
        if not members:
            self._fall_back(function, key, TRAITS_NAMES)
        for member in members:
            promise = self._promise(member)
            for called in self._link_members(key, promise, (*PROMISE_MEMBERS, *AWAITER_MEMBERS)):
                self._link_members(key, self._class_of(called.result_type), AWAITER_MEMBERS)

    def _promise(self, member: Cursor) -> Cursor | None:
        if _kind(member) in CLASS_KINDS:
            return member
        return self._class_of(member.underlying_typedef_type)

    def _initializes(self, variable: Cursor) -> bool:
        return any(
            _kind(node) == "CALL_EXPR" and not self._constexpr(node.referenced)
            for node in variable.walk_preorder()
        )

    def _constexpr(self, function: Cursor | None) -> bool:
        if function is None:
            return False
        usr = function.get_usr()
        known = self.caches.constexpr.get(usr)
        if known is None:
            leading = self.library.between(function.extent.start, function.location)
            tokens = function.translation_unit.get_tokens(extent=leading)
            known = any(token.spelling in CONSTEXPR_KEYWORDS for token in tokens)
            self.caches.constexpr[usr] = known
        return known


def _followed(referenced: Cursor | None) -> bool:
    if referenced is None or _kind(referenced) not in ENTITY_KINDS:
        return False
    local = _kind(referenced) == "VAR_DECL" and _kind(referenced.semantic_parent) in FUNCTION_KINDS
    return not local


def _members(holder: Cursor, names: Sequence[str]) -> list[Cursor]:
    return [
        child
        for child in holder.get_children()
        if _kind(child) in ENTITY_KINDS and child.spelling in names
    ]


_WORKER: dict[str, tuple[Walker, Index]] = {}


def start_worker(request: Request) -> None:
    cindex = bindings.use(request.bindings)
    library = _open(request.libclang, cindex)
    _WORKER["walker"] = (Walker(request, library), cindex.Index.create())


def scan_in_worker(unit: Unit) -> Outcome:
    walker, index = _WORKER["walker"]
    return walker.scan_unit(index, unit)


def _still_running(running: Iterable[tuple[int, Unit, float]], progress: Progress) -> None:
    now = monotonic()
    for number, unit, began in running:
        progress.waiting(number, unit, now - began)


def _merged(outcomes: dict[int, Outcome]) -> Scan:
    total = Scan()
    for number in sorted(outcomes):
        total.merge(outcomes[number].scan)
    return total


def _drive(pool: Executor, units: Sequence[Unit], workers: int, progress: Progress) -> Scan:
    queued = deque(enumerate(units, 1))
    running: dict[Future[Outcome], tuple[int, Unit, float]] = {}
    outcomes: dict[int, Outcome] = {}

    def submit() -> None:
        number, unit = queued.popleft()
        progress.started(number, unit)
        running[pool.submit(scan_in_worker, unit)] = (number, unit, monotonic())

    for _ in range(workers):
        submit()
    while running:
        done = wait(running, timeout=HEARTBEAT, return_when=FIRST_COMPLETED)[0]
        if not done:
            _still_running(running.values(), progress)
        for future in sorted(done, key=lambda finished: running[finished][0]):
            number, unit = running.pop(future)[:2]
            outcomes[number] = future.result()
            progress.finished(number, unit, outcomes[number])
            if queued:
                submit()
    return _merged(outcomes)


def scan(
    units: Sequence[Unit], request: Request, jobs: int, progress: Progress | None = None
) -> Scan:
    workers = min(jobs, len(units))
    pool: Executor
    if workers < 2:
        pool = ThreadPoolExecutor(max_workers=1, initializer=start_worker, initargs=(request,))
    else:
        pool = ProcessPoolExecutor(
            max_workers=workers,
            mp_context=get_context("spawn"),
            initializer=start_worker,
            initargs=(request,),
        )
    with pool:
        return _drive(pool, units, workers, progress or Progress())
