## Plan

Answer the owner's review of 2026-12-20 (14 threads).

## Done

- Restacked onto main aaf0562c; merge probe clean at e730518.
- becf09d tests, e730518 change: slug -> name (key `name`), one error class per catalogue contradiction, a second retirement refused, a never-fetched notes branch refused, tests name pydantic error type and key, `CommentLink` inherits `HasWebUrl`.
- notes suite: 235 passed, 1 known cloud-only failure; ruff, format, code-rules, uv lock clean.
- Replied to all 14 threads, resolved the 9 that are done. Description updated.

## Next

- Owner answers on the 5 open threads: a distinct error for unreadable visibility (changes review_comments save), the `Annotated[CommentLink, CommentUrl()]` evidence field, `HasName`/`HasID` (would need a frozen krrood `HasName`), a shared `web_url` mixin for the exception, and whether private evidence should move rather than be refused.
- CI pytest at e730518 was still running when last read: not checked.
