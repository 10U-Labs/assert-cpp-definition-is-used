from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING, NoReturn

from .scanner import Request, ScanError, display, load, read_units, scan

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .scanner import Definition, Scan, Unit

EXIT_SUCCESS = 0
EXIT_FINDINGS = 1
EXIT_ERROR = 2

DEFAULT_ROOT = "main"


@dataclass(frozen=True)
class Plan:
    units: list[Unit]
    request: Request
    database: str


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError(f"{value} is not a positive count")
    return number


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
        required=True,
        metavar="DIR",
        help="A directory holding compile_commands.json, as CMake writes it.",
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
        help="The libclang shared library to parse with. Defaults to the bundled one.",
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
            "Show the translation units parsed, each place a dependent name falls back "
            "to every entity of that name, the findings and a summary."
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


def prepare(args: argparse.Namespace) -> Plan:
    trees = existing(args.trees)
    sources = existing(args.sources or args.trees)
    exclude = parse_patterns(args.exclude)
    libclang = load(args.libclang)
    database = os.path.join(args.build_dir, "compile_commands.json")
    units = read_units(args.build_dir, sources, exclude)
    if not units:
        shown = ", ".join(display(source) for source in sources)
        raise ScanError(f"{database} lists no translation unit under {shown}")
    request = Request(
        libclang=libclang,
        trees=tuple(trees),
        root_names=tuple(root_names(args.roots)),
        root_headers=tuple(os.path.realpath(h) for h in args.roots_declared_in or ()),
        exclude=tuple(exclude),
    )
    return Plan(units=units, request=request, database=database)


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


def fail(problems: Sequence[str]) -> NoReturn:
    for problem in problems:
        print(f"Error: {problem}", file=sys.stderr)
    sys.exit(EXIT_ERROR)


def announce(plan: Plan) -> None:
    request = plan.request
    print(f"Reading {len(plan.units)} translation unit(s) from {plan.database}.")
    print(f"Checking definitions under: {', '.join(display(t) for t in request.trees)}")
    print(f"Roots: {', '.join(request.root_names)}")
    for header in request.root_headers:
        print(f"Roots declared in: {display(header)}")
    if request.exclude:
        print(f"Excluding patterns: {', '.join(request.exclude)}")
    print()
    for unit in plan.units:
        print(f"Parsing: {display(unit.path)}")


def summarize(plan: Plan, result: Scan, findings: Sequence[Definition]) -> None:
    for site in sorted(result.sites, key=lambda s: (s.path, s.line, s.column, s.name)):
        where = f"{display(site.path)}:{site.line}:{site.column}"
        print(f"Falling back to every entity named {site.name}: {where}")
    print()
    print(f"Translation units parsed: {len(plan.units)}")
    print(f"Definitions checked: {len(result.definitions)}")
    print(f"Roots: {len(result.roots.keys())}")
    print(f"Findings: {len(findings)}")
    for finding in findings:
        print(f"  Dead: {describe(finding)}")


def report(
    args: argparse.Namespace, plan: Plan, result: Scan, findings: Sequence[Definition]
) -> None:
    if args.verbose:
        summarize(plan, result, findings)
    elif args.count:
        print(len(findings))
    elif not args.quiet:
        for finding in findings:
            print(describe(finding))


def main(argv: Sequence[str] | None = None) -> None:
    args = create_parser().parse_args(argv)
    try:
        plan = prepare(args)
        if args.verbose:
            announce(plan)
        result = scan(plan.units, plan.request, args.jobs)
    except ScanError as error:
        fail([str(error)])
    problems = [*result.errors, *unnamed_roots(args, result)]
    if problems:
        fail(problems)
    findings = result.dead()
    if args.fail_fast:
        findings = findings[:1]
    report(args, plan, result, findings)
    sys.exit(EXIT_SUCCESS if args.warn_only or not findings else EXIT_FINDINGS)
