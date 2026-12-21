# Plan item claims

How an item of `plan.yaml` is claimed, renewed, released and taken over; [`plan-schema.md`](./plan-schema.md)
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

A `claim` says who works an item, so two orchestrators sharing a plan do not both start it,
and an item may be claimed ahead of its work. Write your own claim on it with your GitHub
login and your Claude Code session's id (the machine's name where there is no session), the
time you claim the item, and that time again as `renewed_at`; renew it by saving
`renewed_at` later. Save with `--read-at`, so two claims made at once cannot both succeed.

`save-plan.sh` writes every claim it adds or changes in the saving session's name: your
login as GitHub reports it and your session's id. It refuses a claim written in another
person's name, and (exit 5) a save that changes or removes a live claim someone else holds -
another login, or the same login in another session - naming each one. When the save writes
or changes a claim and GitHub does not say which account the session works as, it refuses
(exit 6) instead of guessing.

A claim goes stale when its holder shows no sign of life for `claim_stale_after_hours` (24
by default): no renewal, no commit on the item's branch and no comment on its pull request.
A stale claim may be taken: write your own claim in its place, and the save records the
claim it took as `taken_from`, whatever the session wrote there. When GitHub cannot be read,
the claim is not checked: it counts as neither live nor stale, and is not taken. A claim
dated after the save is refused.

A claim is released by removing it from the item (only its holder may, while it is live), or
by the item being done: a done item holds no claim, so the save drops it. A save that adds
or changes a claim on a done item is refused, so a claim is never dropped unseen.

The plan page shows each item's holder and since when. Session start lists the items this
session holds, the items you hold from another session (only that session may renew or
release them until they go stale), the items others hold, stale claims for their holder to
renew or let go, and claims it could not check.
