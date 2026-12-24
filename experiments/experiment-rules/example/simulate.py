"""
Makes the counted runs of the example: ``python simulate.py`` in this folder.
"""

from __future__ import annotations

import hashlib
import json
import random
import subprocess
from pathlib import Path
from statistics import median

DISTANCES = {"near": 20.0, "far": 60.0}
"""
How far away the cup is in each case, in centimetres.
"""

LOOKS = {"one-look": 1, "three-looks": 3}
"""
How often each solution reads the sensor.
"""


def save_run(*, solution: str, case: str, seed: int, commit: str) -> None:
    """
    Make one run and save its files.

    :param solution: The id of the solution.
    :param case: The name of the case.
    :param seed: The random seed.
    :param commit: The commit whose code runs.
    """
    noise = random.Random(f"{case} {seed}")
    values = [round(DISTANCES[case] + noise.gauss(0, 1), 2) for _ in range(3)]
    values = values[: LOOKS[solution]]
    believed = median(values)
    lines = {
        "states": [{"gripper_at": 0.0}, {"gripper_at": believed}],
        "sensor_values": [{"distance": value} for value in values],
        "decisions": [
            {
                "decision": f"drive {believed} cm",
                "because": f"rule of {solution}: {values}",
            }
        ],
    }
    folder = Path("runs", f"{solution}-{case}-{seed}")
    folder.mkdir(parents=True)
    files = {}
    for kind, entries in lines.items():
        content = "".join(json.dumps(entry) + "\n" for entry in entries).encode()
        (folder / f"{kind}.jsonl").write_bytes(content)
        files[kind] = {
            "path": f"{kind}.jsonl",
            "sha256": hashlib.sha256(content).hexdigest(),
        }
    record = {
        "code_commit": commit,
        "solution": solution,
        "case": case,
        "seed": seed,
        "cost": 0.01 * len(values),
        "outcome": {"stopped_from_cup": round(abs(DISTANCES[case] - believed), 2)},
        "files": files,
    }
    (folder / "run.json").write_bytes(json.dumps(record, indent=1).encode() + b"\n")


if __name__ == "__main__":
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], encoding="utf-8")
    for solution in LOOKS:
        for case in DISTANCES:
            for seed in (1, 2, 3):
                save_run(solution=solution, case=case, seed=seed, commit=head.strip())
