## Plan
- Failing tests: unreadable repository or notes raise UnreadableVisibilityError (naming it); known-private-into-public still raises the old error
- UnreadableVisibilityError in review_comments/exceptions.py, raised by PrivateCommentGuard
## Done
- Branch and draft PR 496
## Next
- Tests, then implementation
