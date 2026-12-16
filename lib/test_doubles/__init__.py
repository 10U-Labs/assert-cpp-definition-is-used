from __future__ import annotations

import fnmatch
import io
import posixpath
from concurrent.futures import Future
from dataclasses import dataclass, field
from types import ModuleType, SimpleNamespace
from typing import IO, TYPE_CHECKING, Any, ClassVar

from assert_cpp_definition_is_used.bindings import MODULE, PACKAGE
from assert_cpp_definition_is_used.scanner import Progress, ScanError

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping, Sequence

    from assert_cpp_definition_is_used.facts import Scan
    from assert_cpp_definition_is_used.scanner import Outcome, Unit

WORK = "/work"
SOURCE = "/work/src/main.cpp"
LIBCLANG = "/usr/lib/llvm-23/lib/libclang-23.so.1"
BINDINGS = "/usr/lib/python3/dist-packages/clang"
NOT_A_LIBRARY = "/work/notes.txt"
TOO_OLD = "/opt/libclang-3.so"
RELEASE = "1.0"
UNLISTED_KIND = 437
UNLISTED_TYPE_KIND = 182
WARNING = 2
ERROR = 3
FATAL = 4


@dataclass(frozen=True)
class FakeKind:
    name: str


@dataclass(frozen=True)
class Kinds:
    def __getattr__(self, name: str) -> FakeKind:
        if name.startswith("_"):
            raise AttributeError(name)
        return FakeKind(name)


K = Kinds()
TK = Kinds()


def _listed(kind: FakeKind | None, number: int) -> FakeKind:
    if kind is None:
        raise ValueError(f"Unknown template argument kind {number}")
    return kind


class LoadFailure(Exception):
    pass


@dataclass(frozen=True)
class FakeLocation:
    file: str | None = SOURCE
    line: int = 1
    column: int = 1
    is_in_system_header: bool = False


@dataclass(frozen=True)
class FakeToken:
    spelling: str


@dataclass(eq=False)
class FakeType:
    listed: FakeKind | None = TK.RECORD
    declaration: FakeCursor | None = None

    @property
    def kind(self) -> FakeKind:
        return _listed(self.listed, UNLISTED_TYPE_KIND)

    def get_canonical(self) -> FakeType:
        return self

    def get_declaration(self) -> FakeCursor | None:
        return self.declaration


@dataclass(frozen=True)
class FakeTypes:
    type: FakeType = field(default_factory=FakeType)
    result: FakeType = field(default_factory=FakeType)
    underlying: FakeType = field(default_factory=FakeType)


@dataclass(frozen=True)
class Redeclarations:
    first: FakeCursor | None = None
    definition: FakeCursor | None = None


@dataclass(frozen=True)
class Methods:
    virtual: bool = False
    default_constructor: bool = False
    defaulted: bool = False


@dataclass(frozen=True)
class Facts:
    definition: bool = False
    methods: Methods = field(default_factory=Methods)
    referenced: FakeCursor | None = None
    redeclarations: Redeclarations = field(default_factory=Redeclarations)
    tokens: tuple[str, ...] = ()
    leading: tuple[str, ...] = ()
    types: FakeTypes = field(default_factory=FakeTypes)


@dataclass(eq=False)
class FakeCursor:
    listed: FakeKind | None
    spelling: str = ""
    usr: str = ""
    location: FakeLocation = field(default_factory=FakeLocation)
    children: list[FakeCursor] = field(default_factory=list)
    parent: FakeCursor | None = None
    facts: Facts = field(default_factory=Facts)

    def __post_init__(self) -> None:
        for child in self.children:
            if child.parent is None:
                child.parent = self

    @property
    def kind(self) -> FakeKind:
        return _listed(self.listed, UNLISTED_KIND)

    @property
    def semantic_parent(self) -> FakeCursor:
        return self.parent or TOP

    @property
    def canonical(self) -> FakeCursor:
        return self.facts.redeclarations.first or self

    @property
    def referenced(self) -> FakeCursor | None:
        return self.facts.referenced

    @property
    def type(self) -> FakeType:
        return self.facts.types.type

    @property
    def result_type(self) -> FakeType:
        return self.facts.types.result

    @property
    def underlying_typedef_type(self) -> FakeType:
        return self.facts.types.underlying

    @property
    def extent(self) -> SimpleNamespace:
        return SimpleNamespace(start=self.location)

    @property
    def translation_unit(self) -> FakeTranslationUnit:
        return FakeTranslationUnit(self, leading=self.facts.leading)

    def get_usr(self) -> str:
        return self.usr

    def get_children(self) -> Iterator[FakeCursor]:
        return iter(self.children)

    def get_definition(self) -> FakeCursor | None:
        return self.facts.redeclarations.definition

    def get_tokens(self) -> list[FakeToken]:
        return [FakeToken(spelling) for spelling in self.facts.tokens]

    def is_definition(self) -> bool:
        return self.facts.definition

    def is_virtual_method(self) -> bool:
        return self.facts.methods.virtual

    def is_default_constructor(self) -> bool:
        return self.facts.methods.default_constructor

    def is_default_method(self) -> bool:
        return self.facts.methods.defaulted

    def walk_preorder(self) -> Iterator[FakeCursor]:
        yield self
        for child in self.children:
            yield from child.walk_preorder()


TOP = FakeCursor(K.TRANSLATION_UNIT)


class BrokenCursor(FakeCursor):
    def get_children(self) -> Iterator[FakeCursor]:
        raise RuntimeError("the walk broke")


@dataclass(frozen=True)
class FakeDiagnostic:
    severity: int
    spelling: str
    location: FakeLocation = field(default_factory=FakeLocation)


@dataclass
class FakeTranslationUnit:
    cursor: FakeCursor
    diagnostics: tuple[FakeDiagnostic, ...] = ()
    leading: tuple[str, ...] = ()
    includes: tuple[str, ...] = ()

    def get_tokens(self, **_where: object) -> list[FakeToken]:
        return [FakeToken(spelling) for spelling in self.leading]

    def get_includes(self) -> Iterator[SimpleNamespace]:
        return iter(SimpleNamespace(include=SimpleNamespace(name=name)) for name in self.includes)


@dataclass
class FakeIndex:
    parsed: Mapping[str, FakeTranslationUnit | Exception]

    def parse(self, path: str, **_options: object) -> FakeTranslationUnit:
        outcome = self.parsed[path]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@dataclass
class FakeLibrary:
    templates: dict[FakeCursor, FakeCursor] = field(default_factory=dict)
    operators: dict[FakeCursor, str] = field(default_factory=dict)
    failure: ClassVar[type[Exception]] = LoadFailure

    def specialized(self, cursor: FakeCursor) -> FakeCursor | None:
        return self.templates.get(cursor)

    def operator(self, cursor: FakeCursor) -> str | None:
        return self.operators.get(cursor)

    def between(
        self, start: FakeLocation, end: FakeLocation
    ) -> tuple[FakeLocation, FakeLocation]:
        return (start, end)


@dataclass
class FakeConfig:
    library_file: ClassVar[str | None] = None
    compatibility_check: ClassVar[bool] = True

    def get_filename(self) -> str:
        return LIBCLANG


def fake_cindex(**parts: object) -> ModuleType:
    module = ModuleType(MODULE)
    vars(module).update(
        Config=type("Config", (FakeConfig,), {}),
        Cursor=SimpleNamespace(from_result=lambda result, _function, _arguments: result),
        SourceRange=SimpleNamespace(from_locations=lambda start, end: (start, end)),
        TranslationUnitLoadError=LoadFailure,
    )
    vars(module).update(parts)
    return module


@dataclass
class FakeLoader:
    executed: list[str]
    name: str
    path: str

    def exec_module(self, _module: ModuleType) -> None:
        self.executed.append(self.path)


@dataclass
class Installed:
    files: set[str]
    links: dict[str, str]
    path: list[str]
    modules: dict[str, ModuleType] = field(default_factory=dict)
    executed: list[str] = field(default_factory=list)

    def glob(self, pattern: str) -> list[str]:
        return fnmatch.filter(sorted(self.files), pattern)

    def realpath(self, name: str) -> str:
        absolute = posixpath.normpath(posixpath.join(WORK, name))
        return self.links.get(absolute, absolute)

    def loader(self, name: str, path: str) -> FakeLoader:
        return FakeLoader(self.executed, name, path)

    def spec(self, name: str, path: str, **options: Any) -> SimpleNamespace:
        return SimpleNamespace(name=name, origin=path, **options)

    def module(self, spec: SimpleNamespace) -> ModuleType:
        module = ModuleType(spec.name)
        vars(module).update(__file__=spec.origin, __path__=spec.submodule_search_locations)
        return module

    def import_module(self, name: str) -> ModuleType:
        module = ModuleType(name)
        folder = self.modules[PACKAGE].__path__[0]
        vars(module).update(__file__=posixpath.join(folder, "cindex.py"))
        self.modules[name] = module
        return module


@dataclass
class FakePool:
    kind: str
    max_workers: int
    initializer: Callable[..., object]
    initargs: tuple[Any, ...]
    mp_context: Any = None

    def __enter__(self) -> FakePool:
        self.initializer(*self.initargs)
        return self

    def __exit__(self, *_details: object) -> None:
        pass

    def submit(self, function: Callable[..., Any], *arguments: Any) -> Future[Any]:
        future: Future[Any] = Future()
        try:
            future.set_result(function(*arguments))
        except ScanError as error:
            future.set_exception(error)
        return future


@dataclass
class Recorder(Progress):
    heard: list[tuple[str, int]] = field(default_factory=list)

    def started(self, number: int, unit: Unit) -> None:
        self.heard.append(("started", number))

    def finished(self, number: int, unit: Unit, outcome: Outcome) -> None:
        self.heard.append(("finished", number))

    def waiting(self, number: int, unit: Unit, seconds: float) -> None:
        self.heard.append(("waiting", number))

    def reused(self, number: int, unit: Unit, outcome: Outcome) -> None:
        self.heard.append(("reused", number))

    def pruned(self, removed: int) -> None:
        self.heard.append(("pruned", removed))


class KeptFile(io.StringIO):
    def __init__(self, files: dict[str, str], path: str) -> None:
        super().__init__()
        self.files = files
        self.path = path

    def close(self) -> None:
        if not self.closed:
            self.files[self.path] = self.getvalue()
        super().close()


def _missing(path: str) -> FileNotFoundError:
    return FileNotFoundError(f"No such file or directory: '{path}'")


@dataclass
class MemoryFiles:
    files: dict[str, str] = field(default_factory=dict)
    folders: set[str] = field(default_factory=set)

    def open_file(self, path: str, mode: str = "r", **_options: object) -> IO[Any]:
        if "absent" in path:
            raise _missing(path)
        if mode == "w":
            return KeptFile(self.files, path)
        if path not in self.files:
            raise _missing(path)
        if mode == "rb":
            return io.BytesIO(self.files[path].encode("utf-8"))
        return io.StringIO(self.files[path])

    def makedirs(self, path: str, **_options: object) -> None:
        if "absent" in path:
            raise _missing(path)
        self.folders.add(path)

    def exists(self, path: str) -> bool:
        return path in self.files

    def listdir(self, path: str) -> list[str]:
        if "absent" in path:
            raise _missing(path)
        inside = (name for name in self.files if posixpath.dirname(name) == path)
        return sorted(posixpath.basename(name) for name in inside)

    def remove(self, path: str) -> None:
        if path not in self.files:
            raise _missing(path)
        del self.files[path]


@dataclass
class FakeStore:
    recalled: dict[str, Scan] = field(default_factory=dict)
    named: list[Scan] = field(default_factory=list)
    kept: dict[str, tuple[list[str], list[str]]] = field(default_factory=dict)
    pruned: list[list[str]] = field(default_factory=list)
    removes: int = 0

    def name(self, part: Scan) -> str:
        self.named.append(part)
        return f"part-{len(self.named)}"

    def keep(self, unit: Unit, read: Sequence[str], parts: Sequence[str]) -> None:
        self.kept[unit.path] = (list(read), list(parts))

    def recall(self, unit: Unit) -> Scan | None:
        return self.recalled.get(unit.path)

    def prune(self, units: Sequence[Unit]) -> int:
        self.pruned.append([unit.path for unit in units])
        return self.removes


def open_library(path: str, _cindex: ModuleType) -> None:
    if path == NOT_A_LIBRARY:
        raise OSError(f"dlopen({path}): not a shared library")
    if path == TOO_OLD:
        raise AttributeError("clang_getCursorUnaryOperatorKind")


def prototype(*_types: object) -> Callable[[tuple[str, Mapping[str, Any]]], Any]:
    return lambda symbol: symbol[1][symbol[0]]


def entity(
    kind: FakeKind,
    spelling: str,
    *children: FakeCursor,
    usr: str | None = None,
    at: FakeLocation | None = None,
    **facts: Any,
) -> FakeCursor:
    return FakeCursor(
        kind,
        spelling,
        f"c:@{spelling}" if usr is None else usr,
        at or FakeLocation(),
        list(children),
        facts=Facts(**facts),
    )


def reference(
    kind: FakeKind,
    target: FakeCursor | None,
    *children: FakeCursor,
    spelling: str = "",
    at: FakeLocation | None = None,
    **facts: Any,
) -> FakeCursor:
    return FakeCursor(
        kind,
        spelling,
        location=at or FakeLocation(),
        children=list(children),
        facts=Facts(referenced=target, **facts),
    )


def unlisted(*children: FakeCursor, spelling: str = "") -> FakeCursor:
    return FakeCursor(None, spelling, children=list(children))


def translation_unit(
    *top: FakeCursor, diagnostics: tuple[FakeDiagnostic, ...] = ()
) -> FakeTranslationUnit:
    root = FakeCursor(K.TRANSLATION_UNIT, children=list(top))
    return FakeTranslationUnit(root, diagnostics)
