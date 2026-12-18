# Orchestration lessons

General lessons from orchestrating issue work in this repository: what each try taught beyond
its own case. No project other than basstler is described here.

## Decisions that hold for every orchestrated run (the owner, 2026-12-18)

- An orchestrator builds nothing and judges nothing; one builder session per issue, a separate judge session for its finished round, at most two judge rounds; the owner reviews and merges every pull request.
- One issue is one or more draft pull requests of at most about 400 hand-written changed lines, each reviewable alone; tests first; the repository's own checks run before a pull request is shown.
- Models: only open-ended work runs on Fable, at medium effort, and never above it; mechanical and routine work on Sonnet at medium, intricate on Opus at medium (at high until the standard below was set), design on Opus at xhigh. "small bug fixes and small items and prs don't need high models".
- "You should always end with the hyperlinks for the things that I need to review, all of them, such that I don't miss any of them and I don't have to look through the chat."
- "Each orchestrator should have an artifact that I communicate through him with, and the progress is reported there, and it has all the logs needed and the things that needs me and the decisions that was made, and it can have tabs [...] We should make it efficient, token efficient, standard layout [...] and all orchestration use the same layout, and we can update how it looks like as we go." (issue 452)
- Saving tokens with the least loss of quality, the standard for every orchestrator on the largest subscription profile (the owner, 2026-12-18: "yes apply all four", "and make it the standard for all orchestrators of this profile"): (1) builders of intricate work run on Opus at medium effort, not high: builders are where the tokens go, and the judge and the whole test suite catch the serious faults at either effort; (2) judges of intricate work stay on Opus at medium; (3) the orchestrator's scheduled check runs every four hours, not hourly, since builders, judges and the owner wake it at once anyway; (4) no new stack is started while many pull requests wait for review, because a review changes things and work built on top is paid twice. Not cut: the second judge round, the designer's level, the full test runs.
- In the review of pull request 450 the owner set `routine` on the `max` scale to Opus at medium ("opus medium").

## What the tries taught

- A child session commits as the assistant unless its brief tells it to set the git identity from the notes branch (`.claude/personal/git-identities/<login>`) before its first commit. The brief of every builder now says so; a kickoff that starts sessions should do it itself (issue 449).
- A verdict that returns within a minute or two carries less weight: read the diff against the brief yourself and let the full checks decide.
- Tell the judge which readers and paths to trace, not only which files changed. On pull request 451 the judge found, by tracing how a plan site is normally published, that a workflow build names no account, which neither the builder nor the brief had seen.
- Leaving part of an issue out is a change of scope: the judge puts it to the owner with options, and the owner's exact words go to the builder with their date.
- `packages/notes/tests/setup/test_plugin_updates.py::test_printing_the_status_with_record_keeps_the_plugin_for_the_site` fails on a cloud session's machine because it reads the machine's cloud marker; it passes with the marker unset.
- The hub's browser tests need a Chromium the orchestrator's machine may be unable to download; report them as not checked there and read them from the workflow's runs.
- A board whose page is a fixed template and whose content is rows costs the orchestrator only the changed rows per pass, and lets the owner answer decisions where they read them.
- Run the whole suite on the top of a stack, merged with the current base: it found a skill document over its length limit that the builder and the judge had both missed. A change to a skill document must run the meta distribution's skill tests.
- Ask the judge to attack the change, not only to read it: "can text passed in break out of its place?", "who is saving?", "feed it a changing message three times" each found a real fault (pull requests 453, 457 and 471).
- Hold the last judge round until the owner's decisions are applied, so the final code is what gets judged.
- A fix goes in a commit of its own, never inside a merge commit; merge commits are signed off too.
- The machine's own Chromium linked under the pinned build's name lets the hub's browser tests run where the pinned build cannot be downloaded.
