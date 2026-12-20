from __future__ import annotations

import unittest

from watchmend.parser import V4Watch, V5Watch, parse

from .helpers import fixture


class ParseV4Tests(unittest.TestCase):
    def test_single_line_entry(self) -> None:
        watch = parse(fixture("stomper"))
        self.assertIsInstance(watch, V4Watch)
        self.assertEqual(watch.version, 4)
        self.assertEqual(watch.version_line, 1)
        self.assertEqual(len(watch.entries), 1)
        entry = watch.entries[0]
        self.assertEqual(entry.line, 2)
        self.assertEqual(
            entry.url,
            "https://pypi.python.org/packages/source/s/stomper/stomper-(.+).tar.gz",
        )
        self.assertIsNone(entry.pattern)

    def test_leading_space_url_and_pattern(self) -> None:
        entry = parse(fixture("junitparser")).entries[0]
        self.assertEqual(entry.url, "https://github.com/weiwei/junitparser/tags")
        self.assertEqual(entry.pattern, r".*/([\d\.]+)\.tar\.gz")

    def test_continuation_lines_and_opts(self) -> None:
        entry = parse(fixture("braceexpand")).entries[0]
        self.assertEqual((entry.line, entry.end_line), (2, 3))
        self.assertEqual(entry.opts, [("uversionmangle", "s/(rc|a|b|c)/~$1/")])
        self.assertEqual(
            entry.url, r"https://pypi.debian.net/braceexpand/braceexpand-(.+)\.tar\.gz"
        )

    def test_three_line_entry(self) -> None:
        entry = parse(fixture("django-contrib-comments")).entries[0]
        self.assertEqual((entry.line, entry.end_line), (2, 4))
        self.assertEqual(entry.url, "https://github.com/django/django-contrib-comments/tags")
        self.assertTrue(entry.pattern.endswith(r"([\d\.]+)\.tar\.gz"))

    def test_quoted_opts_and_unknown_options_are_kept(self) -> None:
        text = 'version=4\nopts="pgpmode=auto, searchmode=plain" https://e.org/x x-(.+).tgz\n'
        entry = parse(text).entries[0]
        self.assertEqual(entry.opts, [("pgpmode", "auto"), ("searchmode", "plain")])

    def test_comments_are_recorded_with_line_numbers(self) -> None:
        text = "# top\nversion=4\n# about the entry\nhttps://e.org/x x-(.+).tgz\n# end\n"
        watch = parse(text)
        self.assertEqual(
            watch.comments, [(1, "# top"), (3, "# about the entry"), (5, "# end")]
        )

    def test_missing_version_line_is_format_one(self) -> None:
        watch = parse("https://e.org/x x-(.+).tgz\n")
        self.assertIsNone(watch.version)
        self.assertEqual(watch.format, 1)

    def test_unparsable_line_is_reported_not_dropped(self) -> None:
        watch = parse("version=4\nopts=\n")
        self.assertEqual(watch.unparsed, [(2, "opts=")])


class ParseV5Tests(unittest.TestCase):
    def test_paragraphs_and_fields(self) -> None:
        watch = parse(fixture("pytest-gitconfig"))
        self.assertIsInstance(watch, V5Watch)
        self.assertEqual(watch.version, 5)
        self.assertEqual(len(watch.paragraphs), 2)
        entry = watch.entries[0]
        self.assertEqual(entry.get("template").value, "Pypi")
        self.assertEqual(entry.get("Dist").value, "pytest-gitconfig")
        self.assertEqual(entry.get("Dist").line, 4)

    def test_continuation_and_comments_in_v5(self) -> None:
        text = (
            "# note\nVersion: 5\n\nTemplate: GitHub\nOwner: o\nProject: p\n"
            "Uversion-Mangle: s/a/b/;\n s/c/d/\nUnknown-Field: kept\n"
        )
        watch = parse(text)
        entry = watch.entries[0]
        self.assertEqual(entry.get("Uversion-Mangle").value, "s/a/b/;\ns/c/d/")
        self.assertEqual(entry.get("Unknown-Field").value, "kept")
        self.assertEqual(watch.comments, [(1, "# note")])


if __name__ == "__main__":
    unittest.main()
