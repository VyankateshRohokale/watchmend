"""The watchmend rules and the code that finds them in a parsed watch file."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .convert import (
    MANGLE_FIELDS,
    Unconvertible,
    convert_v4,
    is_old_pypi,
    last_segment,
    pypi_name,
)
from .parser import V4Watch, V5Watch


@dataclass(frozen=True)
class Rule:
    code: str
    title: str
    severity: str
    explanation: str


RULES: dict[str, Rule] = {
    "DW001": Rule(
        "DW001",
        "watch file format is older than version 5",
        "warning",
        "The first line of debian/watch is version=4 or older. Version 5 is a "
        "deb822 style file with templates for GitHub, GitLab and PyPI, so most "
        "projects need no hand written regular expression any more. watchmend "
        "fix converts a file when the result is certain, and refuses when it "
        "would have to guess.",
    ),
    "DW002": Rule(
        "DW002",
        "old PyPI URL",
        "warning",
        "The URL points at pypi.python.org, pypi.io or pypi.debian.net, hosts "
        "that were used before PyPI changed its file layout. Version 5 has a "
        "Pypi template that only needs Dist: <project name>. Check the result "
        "with verify: if the sdist file name uses an underscore (for example "
        "pytest_gitconfig) while the project name uses a dash, the template "
        "may find nothing.",
    ),
    "DW003": Rule(
        "DW003",
        "PyPI project name has a dash or dot, the sdist may not",
        "info",
        "The Pypi template downloads the sdist from PyPI. Recent sdists are "
        "named with underscores (pytest_gitconfig-1.0.tar.gz) even when the "
        "project name has a dash (pytest-gitconfig), and uscan then finds no "
        "matching files. This rule cannot know the real file name without the "
        "network, so it only points at the risk. Run watchmend verify "
        "--allow-network: if uscan finds no version, set Dist to the name "
        "with underscores or use a Matching-Pattern.",
    ),
    "DW004": Rule(
        "DW004",
        "GitHub pattern may miss tags that start with v",
        "warning",
        "The file name pattern for a GitHub URL starts with a capture group "
        "for digits, so a tag such as v5.0.3 (tarball v5.0.3.tar.gz) does not "
        "match, while older tags without the v still do. uscan then silently "
        "stops at the last tag without a v. Putting v? in front of the group "
        "matches both.",
    ),
    "DW007": Rule(
        "DW007",
        "version mangle rules must be preserved",
        "info",
        "The entry has mangle options such as uversionmangle or "
        "filenamemangle. They change which versions and file names uscan "
        "sees, so a conversion must carry them over. watchmend fix keeps each "
        "one under its version 5 field name (Uversion-Mangle and so on) and "
        "refuses to convert an entry with an option it cannot map. It also "
        "refuses filenamemangle, downloadurlmangle and pagemangle together "
        "with the GitHub template, because the template matches the API tag "
        "URL, so the rule would stop matching and the download would get "
        "another file name (python-atomicwrites became 1.4.1 instead of "
        "python-atomicwrites-1.4.1.tar.gz). Other rule text is copied as it "
        "is, so run verify to check that it still does what it did.",
    ),
}

_VERSION_CLASS_RE = re.compile(r"\\d|\[0-9\]")
_GROUP_AT_START_RE = re.compile(r"^\((?!\?)")
_FIXABLE_RE = re.compile(r"^(?P<head>.*/)(?P<group>\((?!\?)[^)]*\))(?P<tail>.*)$")


@dataclass
class Finding:
    code: str
    severity: str
    line: int
    message: str
    fixable: bool

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def is_github_url(url: str) -> bool:
    return re.match(r"^https?://(?:api\.|www\.)?github\.com/", url) is not None


def pattern_misses_v(pattern: str) -> bool:
    """True when the last path segment of `pattern` starts with a digit group."""
    segment = last_segment(pattern)
    return bool(
        _GROUP_AT_START_RE.match(segment) and _VERSION_CLASS_RE.search(segment)
    )


def add_v_to_pattern(pattern: str) -> str | None:
    """Return `pattern` with ``v?`` before the version group, or None."""
    match = _FIXABLE_RE.match(pattern)
    if match is None or "/" in match.group("group"):
        return None
    if not pattern_misses_v(pattern):
        return None
    return f"{match.group('head')}v?{match.group('group')}{match.group('tail')}"


def analyze(watch: V4Watch | V5Watch) -> list[Finding]:
    """Return the findings for a parsed watch file, ordered by line."""
    findings: list[Finding] = []
    if isinstance(watch, V4Watch):
        findings += _analyze_v4(watch)
    else:
        findings += _analyze_v5(watch)
    return sorted(findings, key=lambda item: (item.line, item.code))


def _analyze_v4(watch: V4Watch) -> list[Finding]:
    findings: list[Finding] = []
    convertible = True
    reason = ""
    try:
        convert_v4(watch)
    except Unconvertible as error:
        convertible = False
        reason = str(error)

    if watch.format < 5:
        suffix = "" if convertible else f"; not converted automatically: {reason}"
        label = "no version line" if watch.version is None else f"version {watch.version}"
        findings.append(
            Finding(
                "DW001",
                RULES["DW001"].severity,
                watch.version_line or 1,
                f"watch file uses format {label}{suffix}",
                convertible,
            )
        )
    for entry in watch.entries:
        if is_old_pypi(entry.url):
            findings.append(
                Finding(
                    "DW002",
                    RULES["DW002"].severity,
                    entry.line,
                    f"old PyPI URL {entry.url}",
                    convertible,
                )
            )
        name = pypi_name(entry.url) if is_old_pypi(entry.url) else None
        if name is not None and _dist_is_risky(name):
            findings.append(
                Finding(
                    "DW003",
                    RULES["DW003"].severity,
                    entry.line,
                    f"after conversion Dist would be {name}, which has a dash "
                    "or dot; the sdist file may use underscores, run verify",
                    False,
                )
            )
        if entry.pattern is not None and is_github_url(entry.url):
            if pattern_misses_v(entry.pattern):
                fixable = convertible or add_v_to_pattern(entry.pattern) is not None
                findings.append(
                    Finding(
                        "DW004",
                        RULES["DW004"].severity,
                        entry.line,
                        f"pattern {entry.pattern} does not match tags that start with v",
                        fixable,
                    )
                )
        mangles = [key for key, _ in entry.opts if key.lower() in MANGLE_FIELDS]
        if mangles:
            names = ", ".join(MANGLE_FIELDS[key.lower()] for key in mangles)
            findings.append(
                Finding(
                    "DW007",
                    RULES["DW007"].severity,
                    entry.line,
                    f"mangle options {', '.join(mangles)} are kept as {names} "
                    "when converting"
                    if convertible
                    else f"mangle options {', '.join(mangles)} need a manual decision; "
                    "the entry is not converted automatically",
                    False,
                )
            )
    return findings


def _dist_is_risky(name: str) -> bool:
    return "-" in name or "." in name


def _analyze_v5(watch: V5Watch) -> list[Finding]:
    findings: list[Finding] = []
    for paragraph in watch.entries:
        template = paragraph.get("Template")
        dist = paragraph.get("Dist")
        if (
            template is not None
            and template.value.lower() == "pypi"
            and dist is not None
            and _dist_is_risky(dist.value)
        ):
            findings.append(
                Finding(
                    "DW003",
                    RULES["DW003"].severity,
                    dist.line,
                    f"Dist {dist.value} has a dash or dot; the sdist file may "
                    "use underscores, run verify",
                    False,
                )
            )
        template = paragraph.get("Template")
        source = paragraph.get("Source")
        github = (template is not None and template.value.lower() == "github") or (
            source is not None and source.value.lower() == "github"
        )
        pattern = paragraph.get("Matching-Pattern")
        if github and pattern is not None and pattern_misses_v(pattern.value):
            findings.append(
                Finding(
                    "DW004",
                    RULES["DW004"].severity,
                    pattern.line,
                    f"Matching-Pattern {pattern.value} does not match tags "
                    "that start with v",
                    add_v_to_pattern(pattern.value) is not None,
                )
            )
    return findings
