"""
The kinds of actions: every module here is imported, so a new kind only needs a class in
one of them.
"""

from __future__ import annotations

import importlib
import pkgutil

for module in pkgutil.iter_modules(__path__):
    importlib.import_module(f"{__name__}.{module.name}")
