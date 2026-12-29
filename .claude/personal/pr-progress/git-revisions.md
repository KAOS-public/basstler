**Plan**
- PR #744: a commit is a `GitCommit`, what git has yet to resolve an `UnresolvedRevision`; both are a `Revision`, neither a `str`.
- Every word given to git is a member of an enum in `basstler.git_vocabulary` (core).

**Done**
- Source, tests and shared test helpers converted; origin/main with #303 merged in; PR opened.
- Review of 2026-12-29 (enums for git strings, whole codebase) done in 6a6167cce; core's tests import no git package.

**Next**
- Watch CI to the end and answer the review.
- Once it or a review-triage PR (#309, #312, #313, #304-#324) merges, adapt the git calls of the other side.
