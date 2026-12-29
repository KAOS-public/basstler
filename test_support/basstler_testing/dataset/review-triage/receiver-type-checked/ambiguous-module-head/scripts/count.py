"""
Calls the result of a factory two directories hold a module of.
"""

from __future__ import annotations

from factories import current

current().update(iterable="word")
