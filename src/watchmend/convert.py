"""Convert version 1 to 4 watch files to version 5, only when it is safe."""

from __future__ import annotations

import re

from .parser import V4Entry, V4Watch

# Version 4 option names with a version 5 field of the same meaning, see
# debian-watch(5).  Any other option is refused, never dropped.
MANGLE_FIELDS = {
    "uversionmangle": "Uversion-Mangle",
    "dversionmangle": "Dversion-Mangle",
    "dirversionmangle": "Dirversion-Mangle",
    "oversionmangle": "Oversion-Mangle",
    "pagemangle": "Page-Mangle",
    "downloadurlmangle": "Download-Url-Mangle",
    "filenamemangle": "Filename-Mangle",
    "pgpsigurlmangle": "Pgp-Sig-Url-Mangle",
}

OLD_PYPI_RE = re.compile(r"^https?://(?:pypi\.python\.org|pypi\.debian\.net|pypi\.io)/")
_PYPI_SOURCE_RE = re.compile(r"/packages/source/[^/]/(?P<name>[^/]+)/")
_PYPI_DEBIAN_RE = re.compile(r"^https?://pypi\.debian\.net/(?P<name>[^/]+)/")
_GITHUB_RE = re.compile(
    r"^https?://(?:www\.)?github\.com/(?P<owner>[^/]+)/(?P<project>[^/]+)/"
    r"(?:tags|releases)/?$"
)
_DEFAULT_SEGMENT_RE = re.compile(r"^\([^()]*\)\\?\.tar\\?\.gz$")


class Unconvertible(Exception):
    """The watch file has no safe automatic version 5 form."""


def is_old_pypi(url: str) -> bool:
    return OLD_PYPI_RE.match(url) is not None


def pypi_name(url: str) -> str | None:
    match = _PYPI_SOURCE_RE.search(url) or _PYPI_DEBIAN_RE.match(url)
    return match.group("name") if match else None


def github_project(url: str) -> tuple[str, str] | None:
    match = _GITHUB_RE.match(url)
    return (match.group("owner"), match.group("project")) if match else None


def last_segment(text: str) -> str:
    return text.rsplit("/", 1)[-1]


def pypi_pattern_is_default(segment: str, name: str) -> bool:
    """True when `segment` is the usual ``name-(version).ext`` pattern."""
    wanted = name.lower().replace("_", "-") + "-("
    return segment.lower().replace("_", "-").startswith(wanted)


def github_pattern_is_default(segment: str) -> bool:
    """True when `segment` is a plain ``(version).tar.gz`` pattern."""
    for prefix in ("(?:v)?", "v?", "v"):
        if segment.startswith(prefix):
            segment = segment[len(prefix) :]
            break
    return _DEFAULT_SEGMENT_RE.match(segment) is not None


# With Template: GitHub, uscan matches the API tag URL (.../git/refs/tags/1.4.1)
# and not a tarball URL, so these options no longer match what they matched in
# version 4. Seen on python-atomicwrites: a kept filenamemangle made uscan name
# the download 1.4.1 instead of python-atomicwrites-1.4.1.tar.gz.
GITHUB_URL_OPTIONS = {"filenamemangle", "downloadurlmangle", "pagemangle"}


def _entry_fields(entry: V4Entry) -> list[tuple[str, str]]:
    fields: list[tuple[str, str]] = []
    for key, value in entry.opts:
        field_name = MANGLE_FIELDS.get(key.lower())
        if field_name is None or value is None:
            raise Unconvertible(f"option {key!r} has no safe version 5 field")
        fields.append((field_name, value))
    return fields


def _template_fields(entry: V4Entry) -> list[tuple[str, str]]:
    pattern = entry.pattern if entry.pattern is not None else entry.url
    if is_old_pypi(entry.url):
        name = pypi_name(entry.url)
        if name is None:
            raise Unconvertible("cannot read the project name from the PyPI URL")
        if not pypi_pattern_is_default(last_segment(pattern), name):
            raise Unconvertible("the PyPI file pattern is not the usual one")
        return [("Template", "Pypi"), ("Dist", name)]
    project = github_project(entry.url)
    if project is not None:
        if entry.pattern is not None and not github_pattern_is_default(
            last_segment(entry.pattern)
        ):
            raise Unconvertible("the GitHub file pattern is not the usual one")
        return [
            ("Template", "GitHub"),
            ("Owner", project[0]),
            ("Project", project[1]),
        ]
    raise Unconvertible("no version 5 template is known for this URL")


def convert_v4(watch: V4Watch) -> str:
    """Return `watch` as version 5 text, or raise `Unconvertible`."""
    if watch.unparsed:
        raise Unconvertible("some lines could not be parsed")
    if len(watch.entries) != 1:
        raise Unconvertible("only watch files with exactly one entry are converted")
    entry = watch.entries[0]
    if entry.policy is not None or entry.script is not None:
        raise Unconvertible("version policy and script fields are not converted")
    template_fields = _template_fields(entry)
    if ("Template", "GitHub") in template_fields:
        risky = sorted(
            key.lower() for key, _ in entry.opts if key.lower() in GITHUB_URL_OPTIONS
        )
        if risky:
            raise Unconvertible(
                f"{', '.join(risky)} would not match the version 5 GitHub template "
                "(it matches the API tag URL, not a tarball URL) and the "
                "download would get another file name; the template already "
                "names the file <project>-<version>.tar.gz, so drop the option "
                "by hand and run verify to see the name"
            )
    fields = template_fields + _entry_fields(entry)

    version_line = watch.version_line or 0
    top = [text for number, text in watch.comments if number < version_line]
    before = [
        text
        for number, text in watch.comments
        if version_line <= number < entry.line
    ]
    after = [text for number, text in watch.comments if number > entry.end_line]

    out = [*top, "Version: 5", ""]
    out += before
    out += [f"{name}: {value}" for name, value in fields]
    if after:
        out += ["", *after]
    return "\n".join(out) + "\n"
