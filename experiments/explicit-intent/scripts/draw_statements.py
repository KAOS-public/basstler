"""Draw 50 of the statements marked checked, with their source, for reading by hand.

Usage: python3 draw_statements.py <work folder with snap/> <out.md>
"""

import json
import pathlib
import random
import sys

from snapshot_source import source_in_snapshot

work, out = map(pathlib.Path, sys.argv[1:])
folder = pathlib.Path(__file__).parent.parent / "statements"
agreeing = [(project, one) for project in ("pypdf", "basstler")
            for one in json.loads((folder / f"{project}.json").read_text()) if one["status"] == "checked"]
text = [f"{len(agreeing)} agreeing statements"]
for number, (project, one) in enumerate(random.Random(50).sample(agreeing, 50), 1):
    text.append(f"\n## {number}. {project} {one['file']}::{one['name']}\n{one['purpose']}")
    for outcome in one["outcomes"]:
        text.append(f"- [{outcome['status']} {outcome.get('calls', {})}] {outcome['text']}\n  `{outcome.get('condition')}`")
    text.append(source_in_snapshot(work, project, f"{one['file']}::{one['name']}"))
out.write_text("\n".join(text))
