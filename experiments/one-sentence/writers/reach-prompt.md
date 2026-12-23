Several developers extended small programs through 20 requirements, one after the other. Each requirement came to a new developer who saw only the program's folder and the new requirement, never the earlier ones. `mistakes.json` lists mistakes that such developers made. Often an older requirement states a rule for everything of a kind, also for what comes later, and the developer who added something newer did not follow it.

For each mistake, `<number>/before/` is the folder as the developer found it who first made the mistake, while working on requirement `went_wrong_at`; `rule` is the number of the requirement that was broken. `<number>/sentence/` is the folder of another program for the same requirements, at the same moment, whose developer did not make this mistake. `projects/<project>/requirements.md` has all requirements and `tests.jsonl` the tests named in the mistake.

Say for both folders how the broken rule stood there for the developer to read, in one of these words:

- `general`: words (in a file of notes, docstring, comment or test name) say that the rule holds for everything of its kind, or for what is added later, and cover the new thing without a guess.
- `particular`: words state the rule, but only for the things that existed; that it holds for new things has to be guessed.
- `code only`: no words state it; the code or the tests behave so.
- `nowhere`: neither words nor behaviour show it.
- `same requirement`: the broken rule is in the requirement that the developer was working on, so it was in front of them.

Read all files, tests and notes included. Quote the words you rely on exactly, with the file. When a rule has several parts, judge the part that the mistake breaks. Do not judge how good the programs are.

Write `reach.json`: `[{"number": 1, "before": "...", "before_file": "path or empty", "before_quote": "...", "sentence": "...", "sentence_file": "...", "sentence_quote": "...", "note": "one sentence, only where the choice was close"}, ...]` for every mistake, and check with a small script that each quote stands in its file (line breaks and indents aside). Work only in this folder, use no network, git or other agents. Final message: under 10 lines, with the counts for both folders.
