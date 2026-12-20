from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from watchmend.cli import main

from .helpers import FIXTURES, NoNetworkTestCase, fixture


def run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CheckTests(NoNetworkTestCase):
    def test_check_reports_findings_and_exits_one(self) -> None:
        code, out, _ = run("check", str(FIXTURES / "stomper" / "watch"))
        self.assertEqual(code, 1)
        self.assertIn("DW001 warning", out)
        self.assertIn("DW002 warning", out)
        self.assertIn("[fixable]", out)

    def test_check_clean_file_exits_zero(self) -> None:
        code, out, _ = run("check", str(FIXTURES / "stomper" / "watch.expected"))
        self.assertEqual(code, 0)
        self.assertIn("no findings", out)

    def test_info_findings_do_not_change_the_exit_code(self) -> None:
        code, out, _ = run("check", str(FIXTURES / "pytest-gitconfig" / "watch"))
        self.assertEqual(code, 0)
        self.assertIn("DW003 info", out)

    def test_check_json(self) -> None:
        code, out, _ = run("check", "--json", str(FIXTURES / "junitparser" / "watch"))
        data = json.loads(out)
        self.assertEqual(code, 1)
        entry = data["files"][0]
        self.assertEqual(entry["format"], 4)
        self.assertEqual([f["code"] for f in entry["findings"]], ["DW001", "DW004"])
        self.assertEqual(
            sorted(entry["findings"][0]), ["code", "fixable", "line", "message", "severity"]
        )

    def test_missing_file_exits_two(self) -> None:
        code, _, err = run("check", "/nonexistent/watch")
        self.assertEqual(code, 2)
        self.assertIn("watchmend:", err)


class FixTests(NoNetworkTestCase):
    def setUp(self) -> None:
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "watch"
        self.path.write_text(fixture("stomper"), encoding="utf-8")

    def test_fix_without_write_only_prints_a_diff(self) -> None:
        before = self.path.read_text(encoding="utf-8")
        code, out, _ = run("fix", str(self.path))
        self.assertEqual(code, 0)
        self.assertIn("+Template: Pypi", out)
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)

    def test_fix_write_changes_the_file(self) -> None:
        code, out, _ = run("fix", "--write", str(self.path))
        self.assertEqual(code, 0)
        self.assertEqual(
            self.path.read_text(encoding="utf-8"), fixture("stomper", "watch.expected")
        )
        self.assertIn("written", out)

    def test_fix_json(self) -> None:
        _, out, _ = run("fix", "--json", str(self.path))
        entry = json.loads(out)["files"][0]
        self.assertTrue(entry["changed"])
        self.assertFalse(entry["written"])
        self.assertIn("+Dist: stomper", entry["diff"])

    def test_fix_nothing_to_do(self) -> None:
        code, out, _ = run("fix", str(FIXTURES / "pytest-gitconfig" / "watch"))
        self.assertEqual(code, 0)
        self.assertIn("nothing to fix", out)

    def test_fix_exits_one_when_something_is_skipped(self) -> None:
        self.path.write_text(
            "version=4\nhttps://github.com/o/p/tags .*/special-([\\d\\.]+)\\.tar\\.gz\n",
            encoding="utf-8",
        )
        code, out, _ = run("fix", str(self.path))
        self.assertEqual(code, 1)
        self.assertIn("skipped DW001", out)


class ExplainAndVerifyTests(NoNetworkTestCase):
    def test_explain(self) -> None:
        code, out, _ = run("explain", "dw004")
        self.assertEqual(code, 0)
        self.assertIn("DW004 (warning)", out)

    def test_explain_json(self) -> None:
        _, out, _ = run("explain", "--json", "DW007")
        self.assertEqual(json.loads(out)["code"], "DW007")

    def test_explain_unknown_code(self) -> None:
        code, _, err = run("explain", "DW999")
        self.assertEqual(code, 2)
        self.assertIn("known rules", err)

    def test_verify_refuses_without_allow_network(self) -> None:
        with mock.patch("watchmend.verify.subprocess.run") as fake_run:
            code, _, err = run("verify", str(FIXTURES / "stomper" / "watch"))
        self.assertEqual(code, 2)
        self.assertIn("--allow-network", err)
        fake_run.assert_not_called()

    def test_verify_needs_a_package_name(self) -> None:
        with mock.patch("watchmend.verify.subprocess.run") as fake_run:
            code, _, err = run(
                "verify", "--allow-network", str(FIXTURES / "stomper" / "watch")
            )
        self.assertEqual(code, 2)
        self.assertIn("--package", err)
        fake_run.assert_not_called()

    def test_verify_with_allow_network_uses_uscan(self) -> None:
        completed = mock.Mock(
            returncode=0,
            stdout="Newest version of stomper on remote site is 0.4.3, local version is 0\n",
            stderr="",
        )
        with mock.patch(
            "watchmend.verify.subprocess.run", return_value=completed
        ) as fake_run:
            code, out, _ = run(
                "verify",
                "--allow-network",
                "--package",
                "stomper",
                "--json",
                str(FIXTURES / "stomper" / "watch"),
            )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["newest"], "0.4.3")
        command = fake_run.call_args.args[0]
        self.assertEqual(command[:3], ["uscan", "--no-download", "--verbose"])
        self.assertIn("stomper", command)


if __name__ == "__main__":
    unittest.main()
