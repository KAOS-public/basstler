Plan: pull request 761, issue 755: set up a repository attached mid-session.

Done: hook on register_repo_root, tests, README; tested at e8f6d94a, locally (one review-triage test fails here and on main, from the container's git address rewrite) and in CI.

Next: the orchestrator reads and merges it.
