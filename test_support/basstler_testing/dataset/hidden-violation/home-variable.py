"""
Breaks one rule in one place, whose text the source holds only with an escape.
"""

from __future__ import annotations


def test_home(monkeypatch):
    """
    Moves the home directory.
    """
    monkeypatch.setenv("HO\x4dE", "/home")
