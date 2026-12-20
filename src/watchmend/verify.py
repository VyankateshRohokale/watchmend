"""Run uscan on a watch file. This is the only code that uses the network."""

from __future__ import annotations

import re
import subprocess
from dataclasses import asdict, dataclass

_FILENAME_RE = re.compile(
    r"Filename \(filenamemangled\) for downloaded file: (?P<name>\S+)"
)
_NEWEST_RE = re.compile(
    r"Newest version of (?P<package>\S+) on remote site is (?P<newest>\S+), "
    r"local version is (?P<local>\S+)"
)


@dataclass
class VerifyResult:
    ok: bool
    package: str
    newest: str | None
    message: str
    returncode: int
    filename: str | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def build_command(path: str, package: str, local_version: str) -> list[str]:
    return [
        "uscan",
        "--no-download",
        "--verbose",
        "--watchfile",
        path,
        "--package",
        package,
        "--upstream-version",
        local_version,
    ]


def run_uscan(path: str, package: str, local_version: str = "0") -> VerifyResult:
    """Run ``uscan --no-download`` and report what it found."""
    command = build_command(path, package, local_version)
    try:
        completed = subprocess.run(
            command, capture_output=True, text=True, check=False, timeout=120
        )
    except FileNotFoundError:
        return VerifyResult(False, package, None, "uscan is not installed", 127)
    except subprocess.TimeoutExpired:
        return VerifyResult(False, package, None, "uscan timed out", 124)
    output = completed.stdout + completed.stderr
    match = _NEWEST_RE.search(output)
    if completed.returncode == 0 and match:
        newest = match.group("newest")
        named = _FILENAME_RE.search(output)
        filename = named.group("name") if named else None
        message = f"uscan found {newest}"
        if filename:
            message += f", download name {filename}"
        return VerifyResult(True, package, newest, message, 0, filename)
    return VerifyResult(
        False, package, None, _failure_message(output), completed.returncode
    )


def _failure_message(output: str) -> str:
    """Return the first uscan warn or error message, with its detail line."""
    lines = output.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("uscan warn:") or line.startswith("uscan error:"):
            message = line.split(":", 1)[1].strip()
            detail = lines[index + 1].strip() if index + 1 < len(lines) else ""
            if detail and not detail.startswith("uscan"):
                message = f"{message}: {detail}"
            return message
    last = [line.strip() for line in lines if line.strip()][-1:]
    return last[0] if last else "uscan found no version"
