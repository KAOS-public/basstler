"""
A core package importing modules of other distributions that share its namespace.
"""

from __future__ import annotations

import basstler.no_such_module  # violation
from basstler.mimic_part import sibling

import basstler.git.commands  # violation
import basstler.text_file
from basstler import git, text_file  # violation
from basstler.git.commands import GitCommandRunner  # violation
from basstler.text_file import TextFile

__all__ = ["GitCommandRunner", "TextFile", "basstler", "git", "sibling", "text_file"]
