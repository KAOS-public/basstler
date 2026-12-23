"""Formats the given files."""

import subprocess
import sys

subprocess.run([sys.executable, "-m", "ruff", "format", "--quiet", *sys.argv[1:]])
