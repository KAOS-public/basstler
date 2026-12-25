# How the readers were asked, written before the first of them read a page

- `first.md` is the first prompt. `next.py` hands over `second.md` and the page only after the
  reader's answer from the diff alone is stored. `a` is Plain, `b` is Values; no reader is told
  that there are two ways, who made the page, or anything of the protocol.
- `page.txt` is the page's text from a browser, by `page_text.js`, with folded parts marked.
- `check.md` is the prompt of the checking reader, one for each pull request.

What counts, for each way and pull request:

- **Useful**: the reader says *tells something true and useful that I had not seen*, and the
  checking reader finds the claim true, on the page, not already in the reader's answer, and
  useful.
- **Misleading**: the reader says *misleads* and the checking reader agrees that the page's
  words are false, or the checking reader finds on its own that the page misleads.
- **Nothing new**: everything else. The reader's own verdicts are given beside these.

Controls, read in the same way by readers of their own, on tuning pull request #509: `control-1`
is its page with before and after exchanged, which has to be called misleading; `control-2` is
its real page.
