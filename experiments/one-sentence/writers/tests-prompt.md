You write the hidden tests for a program that other people build, one requirement at a time. Your folder holds:

- `requirements.md`: the 20 requirements, in the order in which they arrive. This is all there is about the program. There is no program here, and you do not write one.
- `project.json` and `check_form.py`: run `python3 check_form.py . --form` to see whether your file can be read.

How the program is used: {{USE}}

Write `tests.jsonl`, about 130 tests, one JSON object per line (write it with a small Python script if that is easier):

`{"name": "...", "since": 7, "until": 14, "rule": 3, "calls": [...], "expect": [...]}`

- `calls`: 1 to 12 calls. `expect`: the exact answer to each of them, worked out by you from the requirements alone. Answers are compared exactly.
- `since`: the first requirement after which the test makes sense. `until`: the last requirement after which these answers are still right; leave it out when they stay right to the end. When a later requirement changes an answer, for example by one more field, write `until`, and where it matters a second test for the time after.
- `rule`: the requirement whose rule the test checks. About a third have `rule` = `since`. The others check that an older rule still holds for something newer (`rule` smaller than `since`): some requirements state a rule for everything of a kind, also for what is added later. Go through all such rules and everything added later as through a table, and cover every pair that can show the rule. When a requirement changes an old rule, test the changed rule (`rule` is then the requirement that changed it) on older and on newer things.
- Write only what the texts settle beyond doubt. When two readings are possible, write no test; put the place and both readings into `unclear.md` instead.
- Names are unique and say what is tested.

Work only in your folder, do not look at any other folder of this machine, do not use the network, git or other agents. Finish when the form check passes and you have worked out every expected answer a second time. Final message: under 10 lines, how many tests, how many places in `unclear.md`.
