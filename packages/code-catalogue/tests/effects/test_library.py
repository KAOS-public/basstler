"""
Tests that the description of the standard library speaks of what Python really has.
"""

from __future__ import annotations

import inspect
import pkgutil

from basstler.code_catalogue.effects.library import Library


def test_every_function_described_exists():
    """
    A misspelt function would be described and never found, or hide that another is not.
    """
    library = Library.shipped()
    made_up = {
        path
        for path, described in library.classes.items()
        if described.stands_for is not None
    }
    missing = []
    for path in library.functions:
        owner_path, _, name = path.rpartition(".")
        if owner_path in made_up:
            continue
        owner = pkgutil.resolve_name(owner_path)
        if inspect.isroutine(owner):
            continue
        if name not in dir(owner):
            missing.append(path)
    assert missing == []
