"""
Stands in for :mod:`basstler.setup.dependencies` on Windows, printing two missing
requirements on lines that end as Windows ends them.
"""

from __future__ import annotations

import sys

sys.stdout.buffer.write(
    b"a-missing-distribution>=1\r\nanother-missing-distribution\r\n"
)
