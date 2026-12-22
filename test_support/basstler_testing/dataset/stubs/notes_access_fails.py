"""
Stands in for :mod:`basstler.personal_notes.access`, failing before it can tell whether
the session reaches the notes repository, with an error whose last line has no words.
"""

from __future__ import annotations

import sys

sys.exit("the notes remote names no repository\n```")
