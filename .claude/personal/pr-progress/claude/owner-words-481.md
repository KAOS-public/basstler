### Plan
- Nothing left to do on this PR; it stays a draft until the owner marks it ready
### Done
- Owner kept `OwnerWordsReader` holding a `GitHubReader` (no subclass, no rename); replied and resolved; all 8 threads resolved; description updated
- At 743d9a5d: CI all green; merge probe CLEAN against main d0183a4; stack pass success
### Next
- Follow-ups outside this PR: fold `Author` into `GitHubAccount`; `Review.submitted_at` and `PostedIssueComment.created_at` as datetime
