from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, NoReturn

from .cache import open_store
from .scanner import HEARTBEAT, Progress, Request, ScanError, display, load, read_units, scan
from .shards import Saved, combine, disagreements, read_saved, save

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .cache import Store
    from .facts import Definition, Scan, Site
    from .scanner import Outcome, Unit

EXIT_SUCCESS = 0
EXIT_FINDINGS = 1
EXIT_ERROR = 2

DEFAULT_ROOT = "main"


@dataclass(frozen=True)
class Plan:
    units: list[Unit]
    request: Request
    database: str
    listed: list[Unit] = field(default_factory=list)
    shard: tuple[int, int] = (1, 1)
    store: Store | None = None


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError(f"{value} is not a positive count")
    return number


def shard(value: str) -> tuple[int, int]:
    index, _, count = value.partition("/")
    numbers = (int(index), int(count))
    if not 1 <= numbers[0] <= numbers[1]:
        raise argparse.ArgumentTypeError(f"{value} is not INDEX/COUNT, counting from 1")
    return numbers


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="assert-cpp-definition-is-used",
        description=(
            "Assert that every C++ definition in the given trees is reached from a root of "
            "the program. A definition nothing the program runs can reach keeps its tests "
            "and its coverage, so nothing else reports it."
        ),
    )

    parser.add_argument(
        "trees",
        nargs="+",
        metavar="TREE",
        help=(
            "The trees whose definitions are checked. A definition outside them is "
            "followed when working out what is reachable but is never reported."
        ),
    )

    parser.add_argument(
        "--build-dir",
        metavar="DIR",
        help=(
            "A directory holding compile_commands.json, as CMake writes it. Required, "
            "except with --merge."
        ),
    )

    parser.add_argument(
        "--sources",
        action="append",
        default=None,
        metavar="TREE",
        help=(
            "Parse only the translation units whose source file lies under this tree, "
            "repeatable. Together they make up the program. Defaults to the trees."
        ),
    )

    parser.add_argument(
        "--root",
        action="append",
        default=None,
        dest="roots",
        metavar="NAME",
        help=(
            "The fully qualified name of a function the program is entered through, "
            "repeatable. Defaults to main."
        ),
    )

    parser.add_argument(
        "--roots-declared-in",
        action="append",
        default=None,
        metavar="HEADER",
        help="Every function this header declares is a root, repeatable.",
    )

    parser.add_argument(
        "--libclang",
        metavar="PATH",
        help=(
            "The libclang shared library to parse with, from an LLVM installed with its "
            "Python bindings, which are loaded from beside it. Without it, the clang "
            "bindings on the Python path are used with the library they load by default."
        ),
    )

    parser.add_argument(
        "--jobs",
        type=positive,
        default=os.cpu_count() or 1,
        metavar="N",
        help="How many translation units are parsed at once. Defaults to the processors.",
    )

    parser.add_argument(
        "--exclude",
        metavar="PATTERNS",
        help=(
            "Comma-separated glob patterns. A matching source file is not parsed, and a "
            "definition in a matching file is not reported."
        ),
    )

    parser.add_argument(
        "--shard",
        type=shard,
        metavar="INDEX/COUNT",
        help=(
            "Parse only one slice of the translation units: sorted by path, every COUNTth "
            "unit from the INDEXth on. Needs --save."
        ),
    )

    parser.add_argument(
        "--cache",
        metavar="DIR",
        help=(
            "Keep each translation unit's scan in DIR and reuse it on a later run while "
            "the unit's compile command, every file it read, the libclang and this tool "
            "stay the same. Each run removes from DIR what it did not use."
        ),
    )

    split_group = parser.add_mutually_exclusive_group()
    split_group.add_argument(
        "--save",
        metavar="PATH",
        help=(
            "Write what the parsed units hold to PATH, for a later --merge, and report "
            "nothing."
        ),
    )
    split_group.add_argument(
        "--merge",
        nargs="+",
        action="extend",
        metavar="PATH",
        help=(
            "Parse nothing: merge the scans that each shard's --save wrote and report on "
            "them as one whole run would. Takes the trees and the options the shards took."
        ),
    )

    output_group = parser.add_mutually_exclusive_group()
    output_group.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress all output. Exit code indicates success (0) or findings (1).",
    )
    output_group.add_argument(
        "--count",
        action="store_true",
        help="Output only the count of findings.",
    )
    output_group.add_argument(
        "--verbose",
        action="store_true",
        help=(
            "Show each step as it happens: each translation unit as it starts and "
            "finishes, each error and each place a dependent name falls back to every "
            "entity of that name as it is found, each unit still being parsed every "
            f"{HEARTBEAT:.0f} seconds, then the findings and a summary."
        ),
    )

    behavior_group = parser.add_mutually_exclusive_group()
    behavior_group.add_argument(
        "--fail-fast",
        action="store_true",
        help="Report only the first dead definition.",
    )
    behavior_group.add_argument(
        "--warn-only",
        action="store_true",
        help="Always exit with code 0, even if findings exist.",
    )

    return parser


def parse_patterns(patterns_str: str | None) -> list[str]:
    if not patterns_str:
        return []
    return [pattern.strip() for pattern in patterns_str.split(",") if pattern.strip()]


def existing(paths: Sequence[str]) -> list[str]:
    for path in paths:
        if not os.path.exists(path):
            raise ScanError(f"Path not found: {path}")
    return [os.path.realpath(path) for path in paths]


def root_names(roots: Sequence[str] | None) -> list[str]:
    return [name.removeprefix("::") for name in roots] if roots else [DEFAULT_ROOT]


def checked(args: argparse.Namespace, libclang: str, bindings: str) -> Request:
    return Request(
        libclang=libclang,
        bindings=bindings,
        trees=tuple(existing(args.trees)),
        root_names=tuple(root_names(args.roots)),
        root_headers=tuple(os.path.realpath(h) for h in args.roots_declared_in or ()),
        exclude=tuple(parse_patterns(args.exclude)),
    )


def settings(args: argparse.Namespace) -> dict[str, list[str]]:
    request = checked(args, args.libclang or "", "")
    return {
        "trees": sorted(request.trees),
        "--sources": sorted(existing(args.sources or args.trees)),
        "--exclude": sorted(request.exclude),
        "--root": sorted(request.root_names),
        "--roots-declared-in": sorted(request.root_headers),
        "--libclang": [request.libclang] if request.libclang else [],
    }


def prepare(args: argparse.Namespace) -> Plan:
    sources = existing(args.sources or args.trees)
    request = checked(args, *load(args.libclang))
    database = os.path.join(args.build_dir, "compile_commands.json")
    units = read_units(args.build_dir, sources, request.exclude)
    if not units:
        shown = ", ".join(display(source) for source in sources)
        raise ScanError(f"{database} lists no translation unit under {shown}")
    index, count = args.shard or (1, 1)
    return Plan(
        units=units[index - 1 :: count],
        request=request,
        database=database,
        listed=units,
        shard=(index, count),
        store=open_store(args.cache, request) if args.cache else None,
    )


def unnamed_roots(args: argparse.Namespace, result: Scan) -> list[str]:
    problems = [
        f"--root {name} names nothing"
        for name, wanted in zip(args.roots or (), root_names(args.roots))
        if not result.roots.named.get(wanted)
    ]
    problems.extend(
        f"--roots-declared-in {header} declares no function"
        for header in args.roots_declared_in or ()
        if not result.roots.declared.get(os.path.realpath(header))
    )
    return problems


def describe(definition: Definition) -> str:
    where = f"{display(definition.path)}:{definition.line}:{definition.column}"
    return f"{where}: {definition.kind} {definition.name} is reached from no root"


def say(text: str = "") -> None:
    print(text, flush=True)


def complain(label: str, text: str) -> None:
    print(f"{label}: {text}", file=sys.stderr, flush=True)


def duration(seconds: float) -> str:
    return f"{seconds:.1f}s"


def fallback(site: Site) -> str:
    where = f"{display(site.path)}:{site.line}:{site.column}"
    return f"falling back to every entity named {site.name}: {where}"


def fail(problems: Sequence[str]) -> NoReturn:
    for problem in problems:
        complain("Error", problem)
    sys.exit(EXIT_ERROR)


class Loud(Progress):
    def __init__(self, total: int) -> None:
        self.total = total
        self.warned: set[Site] = set()

    def _which(self, number: int, unit: Unit) -> str:
        return f"[{number}/{self.total}]: {display(unit.path)}"

    def _warn(self, sites: set[Site]) -> None:
        fresh = sites - self.warned
        for site in sorted(fresh, key=lambda s: (s.path, s.line, s.column, s.name)):
            complain("Warning", fallback(site))
        self.warned.update(fresh)

    def started(self, number: int, unit: Unit) -> None:
        say(f"Parsing {self._which(number, unit)}")

    def finished(self, number: int, unit: Unit, outcome: Outcome) -> None:
        part = outcome.scan
        took = duration(outcome.parsing + outcome.walking)
        if part.errors:
            say(f"Failed {self._which(number, unit)} in {took} with {len(part.errors)} error(s)")
        else:
            steps = f"parse {duration(outcome.parsing)}, walk {duration(outcome.walking)}"
            say(f"Parsed {self._which(number, unit)} in {took} ({steps})")
        for error in part.errors:
            complain("Error", error)
        self._warn(part.sites)

    def waiting(self, number: int, unit: Unit, seconds: float) -> None:
        say(f"Still parsing {self._which(number, unit)} after {duration(seconds)}")

    def reused(self, number: int, unit: Unit, outcome: Outcome) -> None:
        say(f"Reused {self._which(number, unit)} from the cache")
        self._warn(outcome.scan.sites)

    def pruned(self, removed: int) -> None:
        say(f"Removed {removed} file(s) this run did not use from the cache.")


def announce_check(request: Request) -> None:
    say(f"Checking definitions under: {', '.join(display(t) for t in request.trees)}")
    say(f"Roots: {', '.join(request.root_names)}")
    for header in request.root_headers:
        say(f"Roots declared in: {display(header)}")
    if request.exclude:
        say(f"Excluding patterns: {', '.join(request.exclude)}")


def announce(plan: Plan, jobs: int) -> None:
    say(f"Reading {len(plan.listed)} translation unit(s) from {plan.database}.")
    index, count = plan.shard
    if count > 1:
        say(f"Parsing shard {index}/{count}: {len(plan.units)} of them.")
    announce_check(plan.request)
    say(f"Libclang: {plan.request.libclang}")
    say(f"Bindings: {plan.request.bindings}")
    if plan.store is not None:
        say(f"Cache: {plan.store.directory}")
    say(f"Jobs: {min(jobs, len(plan.units))}")
    say()


def listen(args: argparse.Namespace, plan: Plan) -> Progress:
    if not args.verbose:
        return Progress()
    announce(plan, args.jobs)
    return Loud(len(plan.units))


def tally(units: int, problems: Sequence[str]) -> None:
    say()
    say(f"Translation units parsed: {units}")
    say(f"Errors: {len(problems)}")


def refuse(args: argparse.Namespace, units: int, problems: Sequence[str]) -> None:
    if problems:
        if args.verbose:
            tally(units, problems)
        fail(problems)


def summarize(units: int, result: Scan, findings: Sequence[Definition]) -> None:
    say()
    say(f"Translation units parsed: {units}")
    say(f"Definitions checked: {len(result.definitions)}")
    say(f"Roots: {len(result.roots.keys())}")
    say(f"Warnings: {len(result.sites)}")
    say(f"Findings: {len(findings)}")
    for finding in findings:
        say(f"  Dead: {describe(finding)}")


def report(
    args: argparse.Namespace, units: int, result: Scan, findings: Sequence[Definition]
) -> None:
    if args.verbose:
        summarize(units, result, findings)
    elif args.count:
        say(str(len(findings)))
    elif not args.quiet:
        for finding in findings:
            say(describe(finding))


def parsed(args: argparse.Namespace) -> tuple[Plan, Scan]:
    plan = prepare(args)
    return plan, scan(plan.units, plan.request, args.jobs, listen(args, plan), plan.store)


def keep(args: argparse.Namespace) -> None:
    plan, result = parsed(args)
    refuse(args, len(plan.units), result.errors)
    units = tuple(unit.path for unit in plan.listed)
    save(Saved(args.save, plan.shard, units, settings(args), result))
    if args.verbose:
        index, count = plan.shard
        say()
        say(f"Saved shard {index}/{count} to {args.save}.")


def scanned(args: argparse.Namespace) -> tuple[int, Scan]:
    plan, result = parsed(args)
    return len(plan.units), result


def merged(args: argparse.Namespace) -> tuple[int, Scan]:
    if args.verbose:
        say(f"Merging {len(args.merge)} saved scan(s).")
        announce_check(checked(args, "", ""))
        say()
    saved: list[Saved] = []
    for path in args.merge:
        saved.append(read_saved(path))
        if args.verbose:
            index, count = saved[-1].shard
            say(f"Read shard {index}/{count} from {path}.")
    wanted = settings(args)
    if not args.libclang:
        del wanted["--libclang"]
    problems = disagreements(saved, wanted)
    if problems:
        fail(problems)
    return len(saved[0].units), combine(saved)


def conclude(args: argparse.Namespace, units: int, result: Scan) -> NoReturn:
    refuse(args, units, [*result.errors, *unnamed_roots(args, result)])
    if args.verbose:
        say()
        say("Following references from the roots.")
    findings = result.dead()
    if args.fail_fast:
        findings = findings[:1]
    report(args, units, result, findings)
    sys.exit(EXIT_SUCCESS if args.warn_only or not findings else EXIT_FINDINGS)


def main(argv: Sequence[str] | None = None) -> None:
    parser = create_parser()
    args = parser.parse_args(argv)
    if args.shard and not args.save:
        parser.error("--shard needs --save")
    if args.cache and args.merge:
        parser.error("argument --cache: not allowed with argument --merge")
    if not (args.build_dir or args.merge):
        parser.error("the following arguments are required: --build-dir")
    try:
        if args.save:
            keep(args)
            sys.exit(EXIT_SUCCESS)
        units, result = merged(args) if args.merge else scanned(args)
    except ScanError as error:
        fail([str(error)])
    conclude(args, units, result)
