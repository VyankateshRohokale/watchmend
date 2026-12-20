from __future__ import annotations

import unittest

from watchmend.fix import fix_text, unified_diff
from watchmend.parser import parse
from watchmend.rules import analyze

from .helpers import CONVERTIBLE, fixture


class FixtureFixTests(unittest.TestCase):
    def test_fixed_text_matches_the_expected_file(self) -> None:
        for name in CONVERTIBLE:
            with self.subTest(name=name):
                result = fix_text(fixture(name))
                self.assertEqual(result.fixed, fixture(name, "watch.expected"))
                self.assertEqual(result.skipped, [])

    def test_fix_is_idempotent_and_leaves_no_warnings(self) -> None:
        for name in CONVERTIBLE:
            with self.subTest(name=name):
                fixed = fix_text(fixture(name)).fixed
                again = fix_text(fixed)
                self.assertFalse(again.changed)
                warnings = [i for i in analyze(parse(fixed)) if i.severity != "info"]
                self.assertEqual(warnings, [])

    def test_pytest_gitconfig_is_left_alone(self) -> None:
        result = fix_text(fixture("pytest-gitconfig"))
        self.assertFalse(result.changed)
        self.assertEqual(result.applied, [])

    def test_mangle_rules_are_preserved_exactly(self) -> None:
        brace = fix_text(fixture("braceexpand"))
        self.assertIn("Uversion-Mangle: s/(rc|a|b|c)/~$1/\n", brace.fixed)
        django = fix_text(fixture("django-contrib-comments"))
        self.assertIn(
            r"Filename-Mangle: s/.+\/([\d\.]+)\.tar\.gz/"
            "python-django-contrib-comments$1.tar.gz/\n",
            django.fixed,
        )
        self.assertIn("DW007: uversionmangle kept as Uversion-Mangle", brace.applied)

    def test_diff_names_the_file(self) -> None:
        result = fix_text(fixture("stomper"))
        diff = unified_diff(result, "debian/watch")
        self.assertTrue(diff.startswith("--- a/debian/watch\n+++ b/debian/watch\n"))
        self.assertEqual(unified_diff(fix_text(result.fixed), "x"), "")


class SafetyTests(unittest.TestCase):
    def test_comments_are_kept_when_converting(self) -> None:
        text = (
            "# header comment\nversion=4\n# about the entry\n"
            "https://pypi.debian.net/foo/foo-(.+)\\.tar\\.gz\n# trailing\n"
        )
        fixed = fix_text(text).fixed
        self.assertEqual(
            fixed,
            "# header comment\nVersion: 5\n\n# about the entry\n"
            "Template: Pypi\nDist: foo\n\n# trailing\n",
        )

    def test_unknown_option_blocks_conversion_but_not_the_inline_fix(self) -> None:
        text = (
            "version=4\nopts=pgpmode=auto \\\n"
            "https://github.com/o/p/tags .*/([\\d\\.]+)\\.tar\\.gz\n"
        )
        result = fix_text(text)
        self.assertTrue(result.skipped[0].startswith("DW001: not converted"))
        self.assertIn("pgpmode", result.skipped[0])
        self.assertEqual(
            result.fixed,
            "version=4\nopts=pgpmode=auto \\\n"
            "https://github.com/o/p/tags .*/v?([\\d\\.]+)\\.tar\\.gz\n",
        )

    def test_unusual_file_pattern_is_not_converted(self) -> None:
        text = "version=4\nhttps://github.com/o/p/tags .*/special-([\\d\\.]+)\\.tar\\.gz\n"
        result = fix_text(text)
        self.assertEqual(result.fixed, text)
        self.assertTrue(result.skipped)

    def test_several_entries_are_not_converted(self) -> None:
        text = (
            "version=4\nhttps://pypi.debian.net/a/a-(.+)\\.tar\\.gz\n"
            "https://pypi.debian.net/b/b-(.+)\\.tar\\.gz\n"
        )
        result = fix_text(text)
        self.assertEqual(result.fixed, text)
        self.assertIn("exactly one entry", result.skipped[0])

    def test_version_policy_is_not_converted(self) -> None:
        text = "version=4\nhttps://pypi.debian.net/a/a-(.+)\\.tar\\.gz debian\n"
        result = fix_text(text)
        self.assertEqual(result.fixed, text)

    def test_version_5_pattern_fixed_in_place_keeping_everything_else(self) -> None:
        text = (
            "# keep me\nVersion: 5\n\nTemplate: GitHub\nOwner: o\nProject: p\n"
            "Matching-Pattern: .*/([\\d\\.]+)\\.tar\\.gz\nUnknown-Field: keep\n"
        )
        result = fix_text(text)
        self.assertEqual(
            result.fixed,
            text.replace("Matching-Pattern: .*/(", "Matching-Pattern: .*/v?("),
        )

    def test_no_final_newline_is_preserved(self) -> None:
        text = "Version: 5\n\nTemplate: GitHub\nOwner: o\nProject: p"
        self.assertEqual(fix_text(text).fixed, text)


if __name__ == "__main__":
    unittest.main()
