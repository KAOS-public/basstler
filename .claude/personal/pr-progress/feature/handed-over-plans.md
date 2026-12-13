PR #438 (feature): a plan handed over to someone else leaves the ranking and says so on its page.

Plan:
- handed_over key on the plan (receiver_login, pull_request_url), read into HandoverRecord; validated; dropped from a handover's carried copy.
- offer and export record it on the sender's notes branch.
- Task sources skip every item of a handed-over plan; page masthead shows the receiver and PR.
- Docs; then backfill krrollywood, ontomatic-port, ontomatic-reasoning, knowledge-directed-requests.

Done:
- Branch, draft PR and plan record.

Next:
- Tests first for the model, then implement each part.
