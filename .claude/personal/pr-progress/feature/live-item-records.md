PR #442 (feature): open plan pages pick up an item's new status and pull request from item-records.json beside the page. The local server answers it live from the notes branch; on Pages each build writes it.

Plan:
- Done as planned; open points are in the PR description.

Done:
- Records model, build output, live local route and page script, all with tests. Review fixes pushed in 9f861b8e. Touched suites, ruff and code-rules pass locally.

Next:
- CI and review. Possible follow-up: pass the hub's configured notes branch to the local server.
