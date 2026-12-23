You study one open pull request of a Python repository and say which one of seven groups it
belongs to. Judge for yourself from the code, its history and the facts below.

The current directory is a bare git clone. `main` is the default branch as it stands. The head of
every open pull request is at `refs/open/<number>`. You can run `git` and nothing else; nothing can be
changed. Useful: `git log`, `git diff A...B`, `git merge-base`, `git merge-tree --write-tree main
refs/open/<number>` (prints conflicts), `git merge-base --is-ancestor`.

# The groups

Ask the questions in this order. The first one that is answered with yes decides.

1. **already there** - Is everything it changes already on `main`, or already in another open pull
   request that is to land? A pull request that mainly collects the commits of several others counts as
   holding them. Then it can be closed and nothing is lost.
2. **never merges** - Does its own description say that this pull request is not meant to be merged?
3. **waits** - Does it build on another open pull request, so that that one has to land first?
4. **overtaken** - Has `main` changed so much of the same code since that somebody has to decide
   whether to rebuild it or to drop it? Or does it build on a branch that never landed and that no open
   pull request offers? A conflict that is small, or that a script or a routine edit resolves, does not
   count.
5. **too large** - Is it too long to be read carefully in one sitting of about an hour, so that it
   should be split?
6. **session can finish** - Is there work left that needs no decision of the owner: a small conflict to
   resolve, checks that failed, were stopped or have not run?
7. **ready** - None of the above: it merges cleanly, its checks passed, it can be read in one sitting.

# The pull request

$facts

# Your answer

Study it with git before you answer. Then finish with exactly one JSON object on the last line, and
nothing after it:

{"group": "<one of the seven names>", "reason": "<one or two sentences with the evidence>"}
