"""
Makes a Python that starts with this directory on its path end each line it prints as
Python on Windows does.
"""

from __future__ import annotations

import sys

sys.stdout.reconfigure(newline="\r\n")
