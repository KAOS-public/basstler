PR #438 (feature): a plan handed over to someone else leaves the ranking and says so on its page.

Plan:
- handed_over (receiver_login, pull_request_url) read into HandoverRecord; offer/export record it; task sources skip the plan; page names the receiver.

Done:
- Implemented and pushed (164cbdc8, review fixes c98e1aaa); plan, recommender, plan page and handover tests pass locally.
- Backfilled krrollywood, ontomatic-port, ontomatic-reasoning, knowledge-directed-requests on the CRAM fork's notes branch.

Next:
- CI (hub browser tests left to it); owner's calls: hide start actions on a handed-over page? backfill davidprueser#30's three plans?
