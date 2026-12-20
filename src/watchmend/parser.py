"""Parse debian/watch files in format versions 1 to 4 and version 5.

The parser keeps every physical line, so comments and options it does not
understand are never lost. Nothing here touches the network or the disk.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_V4_VERSION_RE = re.compile(r"^\s*version\s*=\s*(\d+)\s*$", re.IGNORECASE)
_V5_VERSION_RE = re.compile(r"^\s*Version\s*:\s*(\d+)\s*$", re.IGNORECASE)
_V4_ENTRY_RE = re.compile(
    r"""
    ^\s*
    (?:opts\s*=\s*(?:"(?P<quoted>[^"]*)"|(?P<plain>\S+))\s+)?
    (?!opts\s*=)(?P<url>\S+)
    (?:\s+(?P<pattern>\S+))?
    (?:\s+(?P<policy>\S+))?
    (?:\s+(?P<script>\S.*))?
    \s*$
    """,
    re.VERBOSE,
)
_V5_FIELD_RE = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9-]*)\s*:\s*(?P<value>.*)$")


@dataclass
class V4Entry:
    """One URL line of a version 1 to 4 watch file."""

    line: int
    end_line: int
    opts: list[tuple[str, str | None]]
    url: str
    pattern: str | None
    policy: str | None
    script: str | None


@dataclass
class V4Watch:
    """A parsed version 1 to 4 watch file."""

    text: str
    lines: list[str]
    version: int | None
    version_line: int | None
    entries: list[V4Entry]
    comments: list[tuple[int, str]]
    unparsed: list[tuple[int, str]]

    @property
    def format(self) -> int:
        return self.version if self.version is not None else 1


@dataclass
class V5Field:
    name: str
    value: str
    line: int
    end_line: int


@dataclass
class V5Paragraph:
    line: int
    end_line: int
    fields: list[V5Field] = field(default_factory=list)

    def get(self, name: str) -> V5Field | None:
        for item in self.fields:
            if item.name.lower() == name.lower():
                return item
        return None


@dataclass
class V5Watch:
    """A parsed version 5 watch file."""

    text: str
    lines: list[str]
    version: int
    paragraphs: list[V5Paragraph]
    comments: list[tuple[int, str]]

    @property
    def format(self) -> int:
        return self.version

    @property
    def entries(self) -> list[V5Paragraph]:
        return self.paragraphs[1:]


def _split_opts(raw: str) -> list[tuple[str, str | None]]:
    result: list[tuple[str, str | None]] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        key, sep, value = part.partition("=")
        result.append((key.strip(), value if sep else None))
    return result


def _first_content_line(lines: list[str]) -> str | None:
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return line
    return None


def parse(text: str) -> V4Watch | V5Watch:
    """Parse watch file `text`, detecting the format version."""
    lines = text.splitlines()
    first = _first_content_line(lines)
    if first is not None and _V5_VERSION_RE.match(first):
        return _parse_v5(text, lines)
    return _parse_v4(text, lines)


def _parse_v4(text: str, lines: list[str]) -> V4Watch:
    version: int | None = None
    version_line: int | None = None
    entries: list[V4Entry] = []
    comments: list[tuple[int, str]] = []
    unparsed: list[tuple[int, str]] = []
    index = 0
    while index < len(lines):
        number = index + 1
        raw = lines[index]
        stripped = raw.strip()
        if not stripped:
            index += 1
            continue
        if stripped.startswith("#"):
            comments.append((number, raw))
            index += 1
            continue
        match = _V4_VERSION_RE.match(raw)
        if match and version is None and not entries:
            version = int(match.group(1))
            version_line = number
            index += 1
            continue
        logical = raw.rstrip()
        end = index
        while logical.endswith("\\") and end + 1 < len(lines):
            end += 1
            logical = logical[:-1].rstrip() + " " + lines[end].strip()
        logical = logical.rstrip("\\ ").strip()
        entry_match = _V4_ENTRY_RE.match(logical)
        if entry_match is None:
            unparsed.append((number, raw))
        else:
            opts_raw = entry_match.group("quoted")
            if opts_raw is None:
                opts_raw = entry_match.group("plain")
            entries.append(
                V4Entry(
                    line=number,
                    end_line=end + 1,
                    opts=_split_opts(opts_raw) if opts_raw else [],
                    url=entry_match.group("url"),
                    pattern=entry_match.group("pattern"),
                    policy=entry_match.group("policy"),
                    script=entry_match.group("script"),
                )
            )
        index = end + 1
    return V4Watch(text, lines, version, version_line, entries, comments, unparsed)


def _parse_v5(text: str, lines: list[str]) -> V5Watch:
    paragraphs: list[V5Paragraph] = []
    comments: list[tuple[int, str]] = []
    current: V5Paragraph | None = None
    version = 5
    for index, raw in enumerate(lines):
        number = index + 1
        stripped = raw.strip()
        if not stripped:
            current = None
            continue
        if stripped.startswith("#"):
            comments.append((number, raw))
            continue
        if raw[0] in " \t" and current is not None and current.fields:
            last = current.fields[-1]
            last.value += "\n" + stripped
            last.end_line = number
            current.end_line = number
            continue
        match = _V5_FIELD_RE.match(raw)
        if match is None:
            continue
        if current is None:
            current = V5Paragraph(line=number, end_line=number)
            paragraphs.append(current)
        current.fields.append(
            V5Field(match.group("name"), match.group("value").strip(), number, number)
        )
        current.end_line = number
    if paragraphs:
        header = paragraphs[0].get("Version")
        if header is not None and header.value.isdigit():
            version = int(header.value)
    return V5Watch(text, lines, version, paragraphs, comments)
