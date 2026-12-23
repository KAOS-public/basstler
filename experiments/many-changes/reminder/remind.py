"""Ask once, at the end of a session, to compare the program with the statements. It gives no verdict."""

import json
import sys

if not json.load(sys.stdin).get("stop_hook_active"):
    print("Before you finish: go through every statement in statements.md. For each one compare the program with it, a standing one for "
          "every command of the program, and add what is missing for new commands. Repair what differs, then finish.", file=sys.stderr)
    sys.exit(2)
