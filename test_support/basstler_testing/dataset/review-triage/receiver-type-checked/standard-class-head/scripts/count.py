"""
Counts with a counter of the standard library, which the repository has a namesake of.
"""

from __future__ import annotations

from counting.counters import word_counter

word_counter().update(iterable="word")
