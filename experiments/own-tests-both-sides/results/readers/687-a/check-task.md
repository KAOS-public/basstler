Two reviewers read pull request #687 of a Python project, each on their own, and each then
saw a page about it. You check what they claim about their page against the code.

In the directory of this file: `description.md`, `change.diff`, and for each reviewer X (a and
b) `X/answer.md`, what they wrote from the diff alone before the page, `X/page.txt`, the page,
and `X/verdict.json`, their verdict. The code is in the git repository /tmp/claude-0/s/794527064348/scratchpad/room/repository: `git show
f2e05ac9ac6fabc13a76c2389b0fa67c7bf06d7e:<path>` is the code after the change, `git show f2e05ac9ac6fabc13a76c2389b0fa67c7bf06d7e^1:<path>` the code before it. Only
read there. You may run small pieces of code in `/tmp/claude-0/s/794527064348/scratchpad/room/repository` but change nothing. Open nothing else.

For each reviewer write `X/check.json`:

{
  "claim_is_true": true, false, or null when there is no claim,
  "is_on_the_page": true, false or null, whether the page itself says it,
  "was_already_in_answer": true, false or null, whether `X/answer.md` already said it,
  "useful": true, false or null, whether knowing it would change what a reviewer looks at, decides or trusts,
  "misleads": true or false, your own judgement whether a reviewer who believes the page would believe something false about the change; look at every line of the page that is not folded, whatever the reviewer said,
  "misleading_words": the words of the page that do, or "",
  "why": two or three sentences with the code that shows it
}

For a verdict "misleads", `claim_is_true` says whether the page's words are really false.
Do not take the reviewers' word for anything. When both are written, reply only: done.
