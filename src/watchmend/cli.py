"""Command line interface: check, fix, verify and explain."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .fix import fix_text, unified_diff
from .parser import parse
from .rules import RULES, analyze
from .verify import run_uscan

DEFAULT_PATH = "debian/watch"
EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2


def _read(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def _emit(data: object) -> None:
    print(json.dumps(data, indent=2, sort_keys=True))


def _cmd_check(args: argparse.Namespace) -> int:
    files = []
    status = EXIT_OK
    for path in args.paths:
        watch = parse(_read(path))
        findings = analyze(watch)
        if any(item.severity != "info" for item in findings):
            status = EXIT_FINDINGS
        files.append((path, watch.format, findings))
    if args.json:
        _emit(
            {
                "files": [
                    {
                        "path": path,
                        "format": version,
                        "findings": [item.to_dict() for item in findings],
                    }
                    for path, version, findings in files
                ]
            }
        )
        return status
    for path, _, findings in files:
        if not findings:
            print(f"{path}: no findings")
        for item in findings:
            fixable = " [fixable]" if item.fixable else ""
            print(f"{path}:{item.line}: {item.code} {item.severity}: {item.message}{fixable}")
    return status


def _cmd_fix(args: argparse.Namespace) -> int:
    files = []
    status = EXIT_OK
    for path in args.paths:
        result = fix_text(_read(path))
        written = False
        if args.write and result.changed:
            Path(path).write_text(result.fixed, encoding="utf-8")
            written = True
        if result.skipped:
            status = EXIT_FINDINGS
        files.append((path, result, written))
    if args.json:
        _emit(
            {
                "files": [
                    {
                        "path": path,
                        "changed": result.changed,
                        "written": written,
                        "applied": result.applied,
                        "skipped": result.skipped,
                        "diff": unified_diff(result, path),
                    }
                    for path, result, written in files
                ]
            }
        )
        return status
    for path, result, written in files:
        diff = unified_diff(result, path)
        if diff:
            sys.stdout.write(diff)
        for line in result.applied:
            print(f"applied {line}")
        for line in result.skipped:
            print(f"skipped {line}")
        if not result.changed and not result.skipped:
            print(f"{path}: nothing to fix")
        if written:
            print(f"{path}: written")
    return status


def _package_from_changelog(watch_path: str) -> str | None:
    changelog = Path(watch_path).resolve().parent / "changelog"
    try:
        first = changelog.read_text(encoding="utf-8").splitlines()[0]
    except (OSError, IndexError):
        return None
    match = re.match(r"^(\S+) \(", first)
    return match.group(1) if match else None


def _cmd_verify(args: argparse.Namespace) -> int:
    if not args.allow_network:
        print(
            "verify runs uscan, which uses the network; "
            "run it again with --allow-network",
            file=sys.stderr,
        )
        return EXIT_USAGE
    package = args.package or _package_from_changelog(args.path)
    if package is None:
        print("cannot find the package name: use --package", file=sys.stderr)
        return EXIT_USAGE
    result = run_uscan(args.path, package, args.upstream_version)
    if args.json:
        _emit(result.to_dict())
    else:
        status = "ok" if result.ok else "failed"
        print(f"{args.path}: {status}: {result.message}")
    return EXIT_OK if result.ok else EXIT_FINDINGS


def _cmd_explain(args: argparse.Namespace) -> int:
    rule = RULES.get(args.code.upper())
    if rule is None:
        known = ", ".join(sorted(RULES))
        print(f"unknown rule {args.code}; known rules: {known}", file=sys.stderr)
        return EXIT_USAGE
    if args.json:
        _emit(
            {
                "code": rule.code,
                "title": rule.title,
                "severity": rule.severity,
                "explanation": rule.explanation,
            }
        )
    else:
        print(f"{rule.code} ({rule.severity}): {rule.title}\n")
        print(rule.explanation)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="watchmend",
        description="Check, explain and fix debian/watch files. "
        "It never uses the network and never writes a file unless asked.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    check = commands.add_parser("check", help="report problems, change nothing")
    check.add_argument("paths", nargs="*", default=[DEFAULT_PATH])
    check.add_argument("--json", action="store_true", help="machine readable output")
    check.set_defaults(handler=_cmd_check)

    fix = commands.add_parser(
        "fix", help="show the certain fixes as a diff; --write applies them"
    )
    fix.add_argument("paths", nargs="*", default=[DEFAULT_PATH])
    fix.add_argument("--write", action="store_true", help="write the fixed files")
    fix.add_argument("--json", action="store_true", help="machine readable output")
    fix.set_defaults(handler=_cmd_fix)

    verify = commands.add_parser(
        "verify", help="run uscan --no-download (uses the network)"
    )
    verify.add_argument("path", nargs="?", default=DEFAULT_PATH)
    verify.add_argument("--allow-network", action="store_true")
    verify.add_argument("--package", help="source package name")
    verify.add_argument(
        "--upstream-version", default="0", help="version to compare with"
    )
    verify.add_argument("--json", action="store_true", help="machine readable output")
    verify.set_defaults(handler=_cmd_verify)

    explain = commands.add_parser("explain", help="explain a rule code")
    explain.add_argument("code", help="for example DW001")
    explain.add_argument("--json", action="store_true", help="machine readable output")
    explain.set_defaults(handler=_cmd_explain)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except OSError as error:
        print(f"watchmend: {error}", file=sys.stderr)
        return EXIT_USAGE
