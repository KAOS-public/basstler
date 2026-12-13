PR #438 (feature): a plan handed over to someone else leaves the ranking and the site's counts, and is set aside like deferred work.

Plan:
- SetAside (Deferral, HandoverRecord) is the one reason work is not done for now; ranking, leverage, plan page and index read Plan.set_aside_of / set_aside.

Done:
- Pushed: 164cbdc8, review fixes c98e1aaa, page actions 861a78d4, index checkbox 7bf5fe1a, shared SetAside base a796cb4f, counts without set-aside items a269ef6f; plan, recommender and hub site tests pass locally.
- Backfilled krrollywood, ontomatic-port, ontomatic-reasoning, knowledge-directed-requests (davidprueser#31) on the CRAM fork's notes branch.

Next:
- CI (hub browser tests left to it); review.
