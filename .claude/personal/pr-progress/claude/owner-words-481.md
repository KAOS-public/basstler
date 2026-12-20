### Plan
- Wait for the owner's call on the open thread (should `OwnerWordsReader` subclass `GitHubReader`; answered no, offered a rename)
### Done
- Restacked onto main d0183a4; merge probe CLEAN at d461103
- 7 of 8 review threads fixed (e1267759, 743d9a5d), replied to and resolved; description updated; still a draft
- github pytest 475 passed; notes 258 passed, 1 cloud-session-only failure (pre-existing); ruff, format, lock, code-rules pass
### Next
- CI on 743d9a5d: not checked yet
- Follow-ups outside this PR: fold `Author` into `GitHubAccount`; `Review.submitted_at` and `PostedIssueComment.created_at` as datetime
