"""
A factory in one of two modules imported by the same name.
"""

from __future__ import annotations

from shapes.words import Words


def current():
    return Words()
