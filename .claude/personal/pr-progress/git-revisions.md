**Plan**
- PR #744: a commit is a `GitCommit`, what git has yet to resolve an `UnresolvedRevision`; both are a `Revision`, neither a `str`.

**Done**
- Source, tests and shared test helpers converted; origin/main with #303 merged in; PR opened.

**Next**
- Watch CI to the end and answer the review.
- Once it or a review-triage PR (#309, #312, #313, #304-#324) merges, adapt the git calls of the other side.
