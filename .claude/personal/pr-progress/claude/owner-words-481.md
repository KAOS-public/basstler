### Plan
- Wait for the owner's call on the open thread (should `OwnerWordsReader` subclass `GitHubReader`; answered no on Liskov grounds, offered a rename), then carry it out
### Done
- Resolve pass 2026-12-20: stack pass success (main d0183a4, branch up to date); merge probe CLEAN at 743d9a5d; 7 of 8 threads resolved, 1 open; no upstream configured, nothing mirrored
- github pytest 475 passed; notes 258 passed, 1 cloud-session-only failure (pre-existing); ruff, format, lock, code-rules pass (at 743d9a5d)
### Next
- CI on 743d9a5d: ruff and pytest shard 0 passed; shards 1-3 still running when read, so not checked
- Follow-ups outside this PR: fold `Author` into `GitHubAccount`; `Review.submitted_at` and `PostedIssueComment.created_at` as datetime
