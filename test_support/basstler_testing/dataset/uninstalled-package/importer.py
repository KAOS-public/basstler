"""
A module importing from a package that is not installed.
"""

from __future__ import annotations

from uninstalled.locations import NotesLocation

print(str(NotesLocation.NOTES))
