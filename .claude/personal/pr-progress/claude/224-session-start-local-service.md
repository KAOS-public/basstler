Plan
- #224 piece 5, first half (#536): the local-service step runs in the session start's runner.
- Second half in its own pull request: build access, site workflow, merge workflow, this session's page.

Done
- The step, its tests and the judge's three fixes; main (732881a2) merged in at 1bacf89a, suites pass, Windows tests started.

Next
- Wait for the orchestrator's word on #536.
- Start the second half once #536 is merged: it uses the report with nothing to say and session_start_row_as_listed.
