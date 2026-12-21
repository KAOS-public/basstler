#!/usr/bin/env python3
"""
Stands in for ``claude --print``: answers with what it was started with.
"""

from __future__ import annotations

import json
import os
import sys

material = sys.stdin.read()
if material == "crash":
    sys.exit("no credential")
print(
    json.dumps(
        {
            "is_error": material == "give up",
            "result": "the model gave up",
            "total_cost_usd": 0.25,
            "structured_output": {
                "arguments": sys.argv[1:],
                "material": material,
                "files_seen": sorted(os.listdir()),
            },
        }
    )
)
