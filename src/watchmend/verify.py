"""Run uscan on a watch file. This is the only code that uses the network."""

from __future__ import annotations

import re
import subprocess
from dataclasses import asdict, dataclass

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
        return VerifyResult(True, package, newest, f"uscan found {newest}", 0)
    last = [line for line in output.splitlines() if line.strip()][-1:]
    return VerifyResult(
        False,
        package,
        None,
        last[0] if last else "uscan found no version",
        completed.returncode,
    )
