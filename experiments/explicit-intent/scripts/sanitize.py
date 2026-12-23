"""Keep only the measured fields of saved agent results: no session, account or model names.

usage: sanitize.py FOLDER ...
"""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from headless_agent import KEPT

for folder in sys.argv[1:]:
    for path in pathlib.Path(folder).rglob("*.json"):
        saved = json.loads(path.read_text())
        if isinstance(saved, dict) and isinstance(saved.get("result"), dict):
            saved["result"] = {k: saved["result"].get(k) for k in KEPT}
            path.write_text(json.dumps(saved, indent=1))
