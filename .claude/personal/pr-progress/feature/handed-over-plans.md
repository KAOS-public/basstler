PR #438 (feature): a plan handed over to someone else leaves the ranking and says so on its page.

Plan:
- handed_over (receiver_login, pull_request_url) read into HandoverRecord; offer/export record it; task sources skip the plan; its page names the receiver and offers no action; its repository index hides it behind a checkbox and counts none of its items.

Done:
- Implemented and pushed (164cbdc8, review fixes c98e1aaa, page actions hidden 861a78d4, index checkbox 7bf5fe1a); plan, recommender, plan page and handover tests pass locally.
- Backfilled krrollywood, ontomatic-port, ontomatic-reasoning, knowledge-directed-requests (davidprueser#31) on the CRAM fork's notes branch.

Next:
- CI (hub browser tests left to it); review.
