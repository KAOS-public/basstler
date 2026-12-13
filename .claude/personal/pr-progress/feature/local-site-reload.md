PR #441 (feature): a local plan site page served while a rebuild runs reloads itself once that rebuild finishes; a failed rebuild leaves the page and says so.

Plan:
- GET /local-build answers the served build, rebuilding and failure; a page served while rebuilding polls it.

Done:
- Endpoint, reload script and playwright tests in 3c6026ae; kickoff review fixes (state taken before the build is chosen, older failure hidden) in the next commit. Local site tests, ruff and code-rules pass locally.

Next:
- CI; mark ready and review.
