from __future__ import annotations

import io
from concurrent.futures import Future
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, ClassVar

from clang.cindex import CursorKind, TypeKind

from assert_cpp_definition_is_used.scanner import Progress, ScanError

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping

    from assert_cpp_definition_is_used.scanner import Outcome, Unit

WORK = "/work"
SOURCE = "/work/src/main.cpp"
BUNDLED = "/bundled/libclang.so"
NOT_A_LIBRARY = "/work/notes.txt"
TOO_OLD = "/opt/libclang-3.so"
RELEASE = "1.0"
UNLISTED_KIND = 437


@dataclass(frozen=True)
class FakeLocation:
    file: str | None = SOURCE
    line: int = 1
    column: int = 1


@dataclass(frozen=True)
class FakeToken:
    spelling: str


@dataclass(eq=False)
class FakeType:
    kind: TypeKind = TypeKind.RECORD
    declaration: FakeCursor | None = None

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
    listed: CursorKind | None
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
    def kind(self) -> CursorKind:
        if self.listed is None:
            raise ValueError(f"Unknown template argument kind {UNLISTED_KIND}")
        return self.listed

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


TOP = FakeCursor(CursorKind.TRANSLATION_UNIT)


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

    def get_tokens(self, **_where: object) -> list[FakeToken]:
        return [FakeToken(spelling) for spelling in self.leading]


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

    def specialized(self, cursor: FakeCursor) -> FakeCursor | None:
        return self.templates.get(cursor)

    def operator(self, cursor: FakeCursor) -> str | None:
        return self.operators.get(cursor)


@dataclass
class FakeConfig:
    library_file: ClassVar[str | None] = None
    compatibility_check: ClassVar[bool] = True

    def get_filename(self) -> str:
        return BUNDLED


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


class KeptFile(io.StringIO):
    def __init__(self, files: dict[str, str], path: str) -> None:
        super().__init__()
        self.files = files
        self.path = path

    def close(self) -> None:
        if not self.closed:
            self.files[self.path] = self.getvalue()
        super().close()


@dataclass
class MemoryFiles:
    files: dict[str, str] = field(default_factory=dict)

    def open_file(self, path: str, mode: str = "r", **_options: object) -> io.StringIO:
        if "absent" in path:
            raise FileNotFoundError(f"No such file or directory: '{path}'")
        if mode == "w":
            return KeptFile(self.files, path)
        return io.StringIO(self.files[path])


def open_library(path: str) -> None:
    if path == NOT_A_LIBRARY:
        raise OSError(f"dlopen({path}): not a shared library")
    if path == TOO_OLD:
        raise AttributeError("clang_getCursorUnaryOperatorKind")


def prototype(*_types: object) -> Callable[[tuple[str, Mapping[str, Any]]], Any]:
    return lambda symbol: symbol[1][symbol[0]]


def entity(
    kind: CursorKind,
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
    kind: CursorKind,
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
    root = FakeCursor(CursorKind.TRANSLATION_UNIT, children=list(top))
    return FakeTranslationUnit(root, diagnostics)
