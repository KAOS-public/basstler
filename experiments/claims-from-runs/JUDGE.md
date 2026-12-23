# How a "Not held" break is judged

Fixed before any break was drawn. Each break is one small wrong edit of a changed line, after
which every test the tool ran still passed. The judge reads the code at the head commit, the
callers and the tests, and answers for each break:

- `right: true` - a **real gap**: with the break, a user or a caller of the code can observe
  something different in some situation that can happen, and a reviewer would want to know
  that no test notices.
- `right: false` - anything else:
  - *same*: the broken code behaves the same in every situation that can happen;
  - *wording*: only the words of a log line, a help text or a similar text change;
  - *speed*: only a cache or the time taken changes;
  - *noticed*: a test in the repository does notice it, so the claim itself is wrong.

When in doubt the answer is false. Each answer names the situation in which the difference
shows, or why there is none, in one sentence.
