"""
Computes every number of the example from the runs' files: ``python count.py``.
"""

from __future__ import annotations

import json
from pathlib import Path

runs = {
    path.parent.name: json.loads(path.read_bytes())
    for path in sorted(Path("runs").glob("*/run.json"))
}
distances = {
    solution: [
        run["outcome"]["stopped_from_cup"]
        for run in runs.values()
        if run["solution"] == solution
    ]
    for solution in ("one-look", "three-looks")
}
results = {
    "counted_runs": sorted(runs),
    "close_enough": {
        solution: sum(distance < 1 for distance in values) / len(values)
        for solution, values in distances.items()
    },
    "largest_distance": {
        solution: max(values) for solution, values in distances.items()
    },
}
print(json.dumps(results, indent=1))
