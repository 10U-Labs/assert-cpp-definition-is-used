from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from types import ModuleType

from test_doubles import FakeConfig, FakeTranslationUnit, Installed

from assert_cpp_definition_is_used.cache import Store
from assert_cpp_definition_is_used.cli import Plan
from assert_cpp_definition_is_used.facts import Scan
from assert_cpp_definition_is_used.scanner import Unit

WriteTree = Callable[[dict[str, str]], Path]
RunCli = Callable[[list[str]], tuple[int, str, str]]
RunOver = Callable[[dict[str, str], list[str]], tuple[int, str, str]]
StdoutOf = Callable[[dict[str, str], list[str]], str]
StderrOf = Callable[[dict[str, str], list[str]], str]
ExitCodeOf = Callable[[dict[str, str], list[str]], int]
ScanOf = Callable[[dict[str, str], int, tuple[str, ...]], Scan]
DatabaseHolds = Callable[[object], None]
ReadingRaises = Callable[[Exception], None]
LibclangAnswers = Callable[[object, int, int], ModuleType]
Install = Callable[..., Installed]
BindingsAt = Callable[[str | None], type[FakeConfig]]
Parses = Callable[[Mapping[str, FakeTranslationUnit | Exception]], None]
DatabaseLists = Callable[[list[Unit]], list[tuple[str, list[str], list[str]]]]
ScanFinds = Callable[[Plan, Scan], list[tuple[int, Store | None]]]
ScanBreaks = Callable[[Plan, str], None]
Ran = tuple[int, str, str]
SaveShards = Callable[[dict[str, str], list[str]], list[str]]
MergeAfter = Callable[[dict[str, str], dict[str, str], list[str]], Ran]
MergeChanged = Callable[[dict[str, str], dict[str, object], list[str]], Ran]
MergeBare = Callable[[dict[str, str], str | None, list[str]], Ran]
WholeAndSplit = Callable[[dict[str, str], int, list[str]], tuple[Ran, Ran]]
ShardRun = Callable[..., Ran]
Filled = Callable[[dict[str, str], list[str]], Path]
CachedAndFresh = Callable[[dict[str, str], dict[str, str], list[str]], tuple[Ran, Ran]]
Spoiled = Callable[[dict[str, str], str, dict[str, object], list[str]], tuple[Ran, Ran]]
ReadOnly = Callable[[Path], None]
