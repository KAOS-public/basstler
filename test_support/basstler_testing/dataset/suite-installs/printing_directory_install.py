"""
Stands in for a program installing an environment: prints the directory it runs in.
"""

from __future__ import annotations

from pathlib import Path

print(Path.cwd())
