from __future__ import annotations

import unittest

from watchmend.parser import parse
from watchmend.rules import RULES, add_v_to_pattern, analyze, pattern_misses_v

from .helpers import fixture


def codes(text: str) -> list[str]:
    return sorted(item.code for item in analyze(parse(text)))


class FixtureFindingTests(unittest.TestCase):
    def test_stomper(self) -> None:
        self.assertEqual(codes(fixture("stomper")), ["DW001", "DW002"])

    def test_junitparser(self) -> None:
        self.assertEqual(codes(fixture("junitparser")), ["DW001", "DW004"])

    def test_braceexpand(self) -> None:
        self.assertEqual(codes(fixture("braceexpand")), ["DW001", "DW002", "DW007"])

    def test_django_contrib_comments(self) -> None:
        self.assertEqual(
            codes(fixture("django-contrib-comments")), ["DW001", "DW004", "DW007"]
        )

    def test_pytest_gitconfig_has_no_findings_in_v0_1(self) -> None:
        # Known blind spot: the Dist name uses a dash while the PyPI sdist
        # uses an underscore. Only `verify` (uscan) can see that.
        self.assertEqual(codes(fixture("pytest-gitconfig")), [])

    def test_findings_are_fixable_for_convertible_fixtures(self) -> None:
        for name in ("stomper", "junitparser", "braceexpand", "django-contrib-comments"):
            with self.subTest(name=name):
                findings = analyze(parse(fixture(name)))
                dw001 = [item for item in findings if item.code == "DW001"][0]
                self.assertTrue(dw001.fixable)


class RuleDetailTests(unittest.TestCase):
    def test_every_rule_has_an_explanation(self) -> None:
        self.assertEqual(sorted(RULES), ["DW001", "DW002", "DW004", "DW007"])
        for rule in RULES.values():
            self.assertTrue(rule.explanation)

    def test_dw001_is_not_fixable_with_an_unknown_option(self) -> None:
        text = "version=4\nopts=pgpmode=auto https://github.com/o/p/tags .*/v?(\\d+)\\.tar\\.gz\n"
        finding = [i for i in analyze(parse(text)) if i.code == "DW001"][0]
        self.assertFalse(finding.fixable)
        self.assertIn("pgpmode", finding.message)

    def test_dw001_missing_version_line(self) -> None:
        finding = analyze(parse("https://e.org/x x-(.+).tgz\n"))[0]
        self.assertEqual(finding.code, "DW001")
        self.assertIn("no version line", finding.message)

    def test_dw004_not_reported_when_v_is_handled(self) -> None:
        for pattern in (r".*/v?([\d\.]+)\.tar\.gz", r".*/v([\d\.]+)\.tar\.gz"):
            with self.subTest(pattern=pattern):
                text = f"version=4\nhttps://github.com/o/p/tags {pattern}\n"
                self.assertNotIn("DW004", codes(text))

    def test_dw004_only_for_github(self) -> None:
        text = "version=4\nhttps://example.org/tags .*/([\\d\\.]+)\\.tar\\.gz\n"
        self.assertNotIn("DW004", codes(text))

    def test_dw004_in_a_version_5_matching_pattern(self) -> None:
        text = (
            "Version: 5\n\nTemplate: GitHub\nOwner: o\nProject: p\n"
            "Matching-Pattern: .*/([\\d\\.]+)\\.tar\\.gz\n"
        )
        findings = analyze(parse(text))
        self.assertEqual([item.code for item in findings], ["DW004"])
        self.assertEqual(findings[0].line, 6)

    def test_pattern_helpers(self) -> None:
        self.assertTrue(pattern_misses_v(r".*/([\d\.]+)\.tar\.gz"))
        self.assertFalse(pattern_misses_v(r".*/v?([\d\.]+)\.tar\.gz"))
        self.assertEqual(
            add_v_to_pattern(r".*/([\d\.]+)\.tar\.gz"), r".*/v?([\d\.]+)\.tar\.gz"
        )
        self.assertIsNone(add_v_to_pattern(r".*/v?([\d\.]+)\.tar\.gz"))


if __name__ == "__main__":
    unittest.main()
