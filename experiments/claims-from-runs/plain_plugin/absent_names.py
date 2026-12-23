"""
A pytest plugin that sets names a module lacks to ``()``, so a test file importing them
loads; ``ABSENT_NAMES`` lists them as ``module:name`` between commas.
"""

from __future__ import annotations

import importlib
import os

for entry in filter(None, os.environ.get("ABSENT_NAMES", "").split(",")):
    module, _, name = entry.partition(":")
    setattr(importlib.import_module(module), name, ())
