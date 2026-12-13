PR #441 (feature): a local plan site page served while a rebuild runs reloads itself once that rebuild finishes; a failed rebuild leaves the page and says so.

Plan:
- Server answers GET /local-build with the served build's time, rebuilding and failure (tests first).
- Build status on a page served while rebuilding carries a script polling it: reload on a newer build, show the failure otherwise (playwright tests).

Done:
- Branch, draft PR and plan record.

Next:
- Tests, then implementation; ruff, code-rules, push; kickoff review.
