"""Shared test helpers. No test here uses the network."""

from __future__ import annotations

import socket
import unittest
from pathlib import Path
from unittest import mock

FIXTURES = Path(__file__).parent / "fixtures"
CONVERTIBLE = ["stomper", "junitparser", "braceexpand", "django-contrib-comments"]
ALL_FIXTURES = CONVERTIBLE + ["pytest-gitconfig"]


def fixture(name: str, filename: str = "watch") -> str:
    return (FIXTURES / name / filename).read_text(encoding="utf-8")


class NoNetworkTestCase(unittest.TestCase):
    """Fails a test that tries to open a socket."""

    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.object(
            socket,
            "socket",
            side_effect=AssertionError("network used in a test"),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
