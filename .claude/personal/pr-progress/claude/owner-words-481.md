### Plan (resolving the owner's 8 review threads, auto mode)
- Rename `PostMarker` to `GitHubPostMarker`
- Reader: owner is a `GitHubAccount`; drop `PullRequestSource`, read reviews and comments over REST for one `PullRequestReference`
- `OwnerWord` becomes `PullRequestWords` with author, `written_at: datetime`, `says_something` and `is_written_by_session`
- Tests build payloads with `RestReview(...).to_json()` and `PostedIssueComment(...).to_json()`; pin that a bare Claude Code link drops the body (owner chose: keep dropping)
- Reply to every thread, update the description, push via maintenance push
### Done
- Stack pass: restacked onto main d0183a4; merge probe CLEAN at d461103
### Next
- Implement the plan
