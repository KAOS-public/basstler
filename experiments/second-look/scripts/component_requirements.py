"""Prints the libraries that components of Home Assistant need, with those of the components they depend on.

Usage: component_requirements.py COMPONENT...
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> None:
    """Follows the dependencies the manifests name."""
    waiting, seen, needed = sys.argv[1:], set(), set()
    while waiting:
        name = waiting.pop()
        manifest = Path("homeassistant/components") / name / "manifest.json"
        if name in seen or not manifest.exists():
            continue
        seen.add(name)
        read = json.loads(manifest.read_text(encoding="utf-8"))
        needed.update(read.get("requirements", []))
        waiting += read.get("dependencies", []) + read.get("after_dependencies", [])
    print(*sorted(needed), sep="\n")


if __name__ == "__main__":
    main()
