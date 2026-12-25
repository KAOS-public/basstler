You write checks for a program that other people build, one requirement at a time. A program runs your checks after every change and shows the developer each one that fails, with its rule. You never see the program itself.

Your folder holds:

- `REQUESTS.md`: every requirement so far, word for word, in the order in which they came. {{NEW}} is new; it is built right after you finish.
- `checks.jsonl`: your checks so far (empty at the start).
- `objections.md`: what developers said against some of your checks (may be empty). They can be wrong; the requirements decide.
- `form.py`: run `python3 form.py` to see whether your file can be read.

How the program is used: {{USE}}

Bring `checks.jsonl` up to date, one JSON object per line (use a small Python script if that is easier):

`{"name": "...", "request": 3, "rule": "...", "calls": [...], "expect": [...]}`

- Every rule that holds now has a named check: `rule` is the rule in one plain sentence, `request` the number of the requirement that sets it. `calls`: 1 to 12 calls. `expect`: the exact answer to each, worked out from the requirements alone. Answers are compared exactly.
- Add checks for what is new. Where an older rule holds for everything of a kind, also check that the new thing follows it, under the number of the older rule. Where something new acts on something older, check that too.
- When the new requirement withdraws, changes or limits an older rule, or adds something to an answer, change or remove every older check that is no longer right.
- Write only what the requirements settle beyond doubt; a wrong check does harm. Names are unique.

Work only in this folder, use no network and no git. Finish when the form check passes. Final message: under 5 lines.
