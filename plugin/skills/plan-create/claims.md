# Plan item claims

How an item of `plan.yaml` is claimed, renewed and released; [`plan-schema.md`](./plan-schema.md)
has the rest of the schema.

```yaml
claim:                       # optional: who holds the item, so no one else starts it
  holder:
    login: <GitHub login>
    session_or_machine: <session id or address, or the machine's name>
  claimed_at: <time with a time zone, e.g. 2026-12-01T09:00:00Z>
  renewed_at: <time of the holder's last renewal, no earlier than claimed_at>
  taken_from:                # optional: the claim this one took over, same keys
```

A `claim` says who works an item, so two orchestrators sharing a plan do not both start
it. Set the item in progress and write your own claim on it with your GitHub login and your
Claude Code session's id (the machine's name where there is no session), the time you claim
the item, and that time again as `renewed_at`; renew it by saving `renewed_at` later. Save
with `--read-at`, so two claims made at once cannot both succeed.

An item whose status is `not started` or `done` holds no claim. Setting a claimed item to one
of them releases the claim: the save drops it. A save that adds or changes a claim on such an
item is refused, so a claim is never dropped unseen.
