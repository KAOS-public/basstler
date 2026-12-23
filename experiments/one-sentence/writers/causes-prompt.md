Several people built the same small program from the same requirements. Your folder holds:

- `requirements.md`: what the program must do. Each requirement came after the one before; later ones may change earlier ones.
- `A/`, `B/`, ...: the code of each finished program, without its tests.
- `A-failed.jsonl`, ...: the hidden tests each program fails, with the calls, the right answers and the first wrong answer. An empty file means that it fails none.

Find for every failing test the error in the program that causes it, by reading and by running the code. Tests that fail because of the same error belong to one cause: one place or one misunderstanding that a developer would repair in one go. The same misunderstanding repeated in several commands is one cause. Two different errors are two causes even when they concern the same command.

For each cause decide whether the requirements can honestly be read in the way the program behaves (`open`: true) or not (false). When you think that a test itself is wrong, also set `open` to true and say so.

Judge all programs by the same measure: when the same error is in several programs, use the same words for it.

Write `causes.json`: `{"A": [{"cause": "one plain sentence", "rule": <number of the requirement that is broken>, "kind": "old rule not applied to something newer" | "old behaviour broken by a later change" | "new requirement not met", "tests": ["name", ...], "open": false, "why_open": ""}], "B": [], ...}`, with every program and every failing test in exactly one cause. Check that with a small script.

Work only in your folder, do not look at any other folder of this machine, use no network, git or other agents. Final message: under 8 lines.
