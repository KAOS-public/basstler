## Plan

Answer the owner's review of 2026-12-20 (14 threads), read at head 1eeab69 (restacked on main aaf0562c, merge probe clean; CI at that head queued, not checked yet).

1. Rename `slug` to `name` (key `name`, `refines` names it). krrood's `HasName` is a non-frozen dataclass and `HasID` holds a UUID, so neither can be inherited.
2. Catalogue faults become subclasses of `InconsistentCatalogueError`, one per contradiction.
3. Refuse a retirement of an entry an earlier refinement already retired.
4. Reading from a notes branch that was never fetched raises, instead of reading as empty.
5. Tests name the pydantic error type and field, not bare `ValidationError`.
6. `CommentLink` takes `web_url` from `HasWebUrl`.
7. Reply only: evidence annotation (thread on `evidence`), where private evidence goes, unreadable visibility (owner's call), ripple-down rules.

## Done

- Stack pass, merge probe, review threads read.

## Next

- Tests first, then each change; ruff, format, code-rules, pytest; push; replies.
