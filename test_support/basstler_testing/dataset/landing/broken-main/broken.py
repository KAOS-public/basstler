"""
A module that never runs, so the example project's tests fail whatever is merged.
"""

from __future__ import annotations

from greeting import missing_greeting

GREETING = missing_greeting("Nobody")
"""
What it never says.
"""
