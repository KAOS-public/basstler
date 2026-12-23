"""Formats the given files."""

from __future__ import annotations

import subprocess
import sys

subprocess.run([sys.executable, "-m", "ruff", "format", "--quiet", *sys.argv[1:]])
