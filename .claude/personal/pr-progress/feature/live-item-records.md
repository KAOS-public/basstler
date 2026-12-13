PR #442 (feature): open plan pages pick up an item's new status, branch and pull request from a records JSON beside the page (served live locally, rebuilt on Pages).

Plan:
- Model the plan's item records as JSON (status, branch, PR number) from the existing plan model.
- Build writes it beside each plan page; local server answers it live from plan.yaml on the notes branch.
- Plan page JS re-reads it on recheck, updates the status chip, counts and PR chip, then rechecks new PRs.
- Tests: records JSON, local server route, rendered page attributes.

Done:
- Design chosen with the user (records JSON, no js-yaml); draft PR opened and the item recorded.

Next:
- Read cards.py, plan_page.py and the local server; write the tests first.
