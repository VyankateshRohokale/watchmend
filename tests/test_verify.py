from __future__ import annotations

import subprocess
import unittest
from unittest import mock

from watchmend.verify import build_command, run_uscan

from .helpers import NoNetworkTestCase


def completed(returncode: int, stdout: str = "", stderr: str = "") -> mock.Mock:
    return mock.Mock(returncode=returncode, stdout=stdout, stderr=stderr)


class VerifyTests(NoNetworkTestCase):
    def test_command_never_downloads(self) -> None:
        command = build_command("debian/watch", "foo", "1.0")
        self.assertEqual(
            command,
            [
                "uscan",
                "--no-download",
                "--verbose",
                "--watchfile",
                "debian/watch",
                "--package",
                "foo",
                "--upstream-version",
                "1.0",
            ],
        )

    def test_found_version(self) -> None:
        out = "Newest version of foo on remote site is 5.0.3, local version is 0\n"
        with mock.patch("subprocess.run", return_value=completed(0, out)):
            result = run_uscan("debian/watch", "foo")
        self.assertTrue(result.ok)
        self.assertEqual(result.newest, "5.0.3")

    def test_the_download_file_name_is_reported(self) -> None:
        out = (
            "uscan info: Filename (filenamemangled) for downloaded file: 2.2.0\n"
            "Newest version of foo on remote site is 2.2.0, local version is 0\n"
        )
        with mock.patch("subprocess.run", return_value=completed(0, out)):
            result = run_uscan("debian/watch", "foo")
        self.assertEqual(result.filename, "2.2.0")
        self.assertIn("download name 2.2.0", result.message)

    def test_nothing_found(self) -> None:
        err = "uscan warn: In debian/watch no matching hrefs for watch line\n"
        with mock.patch("subprocess.run", return_value=completed(1, "", err)):
            result = run_uscan("debian/watch", "foo")
        self.assertFalse(result.ok)
        self.assertIn("no matching hrefs", result.message)

    def test_real_uscan_no_match_output(self) -> None:
        # Output captured from uscan 2.x for the pytest-gitconfig watch file.
        err = (
            "uscan info: Option --watchfile=debian/watch used\n"
            "uscan warn: In debian/watch no matching files for watch source\n"
            "  https://pypi.debian.net/pytest-gitconfig/\n"
            "uscan info: Scan finished\n"
        )
        with mock.patch("subprocess.run", return_value=completed(1, "", err)):
            result = run_uscan("debian/watch", "pytest-gitconfig")
        self.assertEqual(
            result.message,
            "In debian/watch no matching files for watch source: "
            "https://pypi.debian.net/pytest-gitconfig/",
        )

    def test_uscan_missing(self) -> None:
        with mock.patch("subprocess.run", side_effect=FileNotFoundError):
            result = run_uscan("debian/watch", "foo")
        self.assertFalse(result.ok)
        self.assertEqual(result.returncode, 127)

    def test_timeout(self) -> None:
        error = subprocess.TimeoutExpired("uscan", 120)
        with mock.patch("subprocess.run", side_effect=error):
            result = run_uscan("debian/watch", "foo")
        self.assertEqual(result.returncode, 124)


if __name__ == "__main__":
    unittest.main()
