"""Apply the fixes that are certain, and leave everything else alone."""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field

from .convert import MANGLE_FIELDS, Unconvertible, convert_v4, is_old_pypi
from .parser import V4Watch, V5Watch, parse
from .rules import add_v_to_pattern, is_github_url, pattern_misses_v


@dataclass
class FixResult:
    original: str
    fixed: str
    applied: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return self.original != self.fixed


def fix_text(text: str) -> FixResult:
    """Return `text` with every certain fix applied."""
    watch = parse(text)
    result = FixResult(original=text, fixed=text)
    if isinstance(watch, V4Watch):
        _fix_v4(watch, result)
    else:
        _fix_v5(watch, result)
    return result


def _fix_v4(watch: V4Watch, result: FixResult) -> None:
    if not watch.entries:
        return
    try:
        result.fixed = convert_v4(watch)
    except Unconvertible as error:
        if watch.format < 5:
            result.skipped.append(f"DW001: not converted: {error}")
        _fix_v4_in_place(watch, result)
        return
    result.applied.append("DW001: converted to format version 5")
    entry = watch.entries[0]
    if is_old_pypi(entry.url):
        result.applied.append("DW002: old PyPI URL replaced by Template: Pypi")
    if entry.pattern is not None and is_github_url(entry.url):
        if pattern_misses_v(entry.pattern):
            result.applied.append(
                "DW004: file name pattern replaced by Template: GitHub"
            )
    for key, _ in entry.opts:
        if key.lower() in MANGLE_FIELDS:
            result.applied.append(
                f"DW007: {key} kept as {MANGLE_FIELDS[key.lower()]}"
            )


def _fix_v4_in_place(watch: V4Watch, result: FixResult) -> None:
    lines = list(watch.lines)
    for entry in watch.entries:
        if entry.pattern is None or not is_github_url(entry.url):
            continue
        new_pattern = add_v_to_pattern(entry.pattern)
        if new_pattern is None:
            continue
        for index in range(entry.line - 1, entry.end_line):
            if entry.pattern in lines[index]:
                lines[index] = lines[index].replace(entry.pattern, new_pattern, 1)
                result.applied.append(
                    f"DW004: line {index + 1}: v? added before the version group"
                )
                break
    result.fixed = _join(lines, watch.text)


def _fix_v5(watch: V5Watch, result: FixResult) -> None:
    lines = list(watch.lines)
    for paragraph in watch.entries:
        template = paragraph.get("Template")
        source = paragraph.get("Source")
        github = any(
            item is not None and item.value.lower() == "github"
            for item in (template, source)
        )
        pattern = paragraph.get("Matching-Pattern")
        if not github or pattern is None or not pattern_misses_v(pattern.value):
            continue
        new_pattern = add_v_to_pattern(pattern.value)
        index = pattern.line - 1
        if (
            new_pattern is None
            or pattern.end_line != pattern.line
            or pattern.value not in lines[index]
        ):
            result.skipped.append(f"DW004: line {pattern.line}: not changed")
            continue
        lines[index] = lines[index].replace(pattern.value, new_pattern, 1)
        result.applied.append(
            f"DW004: line {pattern.line}: v? added before the version group"
        )
    result.fixed = _join(lines, watch.text)


def _join(lines: list[str], original: str) -> str:
    text = "\n".join(lines)
    return text + "\n" if original.endswith("\n") else text


def unified_diff(result: FixResult, path: str) -> str:
    """Return the fix as a unified diff, empty when nothing changed."""
    return "".join(
        difflib.unified_diff(
            result.original.splitlines(keepends=True),
            result.fixed.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
        )
    )
