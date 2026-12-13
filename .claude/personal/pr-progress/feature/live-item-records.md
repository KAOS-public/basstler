PR #442 (feature): an open plan page re-reads its items' records (status, pull request) and updates the cards that changed.

Plan:
- Records JSON beside each page; local server answers it live from plan.yaml on the notes branch.

Done:
- Feature, tests, code review fixes (9f861b8e).
- Merged main (#441 reload) in b98bbf08; review answered in efc88d45 (records are JSONSerializable, keyed by card id); threads replied.

Next:
- CI and review on #442; the hub-configured notes branch is not yet passed to the local server.
