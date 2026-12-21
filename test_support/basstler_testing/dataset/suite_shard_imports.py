"""
Prints the ``basstler`` modules that loading the suite's shard plugin imports, as a JSON
list.
"""

from __future__ import annotations

import importlib
import json
import sys


def print_imported_modules() -> None:
    """
    Load the plugin and print each module of the ``basstler`` package it loaded.
    """
    importlib.import_module("basstler_testing.suite_shard")
    print(json.dumps([name for name in sys.modules if name.startswith("basstler.")]))


if __name__ == "__main__":
    print_imported_modules()
