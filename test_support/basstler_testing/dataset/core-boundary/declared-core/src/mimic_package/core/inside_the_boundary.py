"""
A core module that loads only core modules, core dependencies, what those require and
the standard library when it is loaded.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import jinja2
import markupsafe

from mimic_package.core import sibling

if TYPE_CHECKING:
    from matplotlib import figure

__all__ = ["figure", "jinja2", "json", "markupsafe", "sibling"]
