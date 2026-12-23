"""
Print the counts the report gives, from the files under ``data``.
"""

from __future__ import annotations

import json
from pathlib import Path
from statistics import median

DATA = Path(__file__).resolve().parents[1] / "data"
"""
What the runs wrote.
"""

if __name__ == "__main__":
    for name in ("fresh", "building", "planted"):
        lines = (DATA / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
        records = [json.loads(line) for line in lines]
        places = {
            form: {
                (record["pull_request"], report["path"], report["line"])
                for record in records
                for report in record[form]["reports"]
            }
            for form in "AB"
        }
        for form, other in ("AB", "BA"):
            seconds = [record[form]["seconds"] for record in records]
            print(
                f"{name}, form {form}: {len(places[form])} reports in",
                f"{len({place[0] for place in places[form]})} of {len(records)}",
                f"pull requests, {len(places[form] - places[other])} not in {other};",
                f"median {median(seconds):.1f} s, slowest {max(seconds):.1f} s, median",
                f"load {median(record[form]['load'] for record in records):.1f};",
                f"{sum(bool(record[form]['errors']) for record in records)} errors",
            )
