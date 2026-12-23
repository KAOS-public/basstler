You write the hidden test scenarios for a program that other people build, one requirement at a time. The folder holds:

- `requirements.md`: the 21 requirements, in the order in which they arrive. This is all there is about the program. There is no program here.
- `commands.json`: for each command the order of its fields in the short form below, and under `_since` the requirement that adds it.
- `check_form.py`: run `python3 check_form.py . --form` to see whether your file can be read.

Write `scenarios.txt` with about 180 scenarios, two lines each:

```
<since> <rule> <short name>
command; command; command
```

- `since`: the first requirement after which the scenario makes sense: at least the largest requirement that adds a command, field or rule it uses.
- `rule`: the requirement whose rule the scenario checks. About a third should have `rule` = `since`. The others check that an older rule still holds for something newer (`rule` smaller than `since`); spread them over all older rules and all newer commands, so that every standing rule meets every later command that it concerns at least once: go through them as through a table. When a later requirement changes an old rule, check the changed rule (`rule` is then the requirement that changed it) also for commands that are older and newer than the change.
- Short form of a command: its name and its field values in the order of `commands.json`, separated by blanks: `deposit ann 5`. Values are JSON or bare words; text with blanks stands in double quotes; `@ann` adds the field `by`, `#2` adds the field `first` with the value 2. Lists of commands: `batch [deposit ann 5; undo]`. Lists of objects: `split ann [bob 2, cid 1] 100`. Other lists: `join hall [a,b]`. Any command can also be written as a JSON object, which allows leaving out or adding fields.
- Each scenario starts with an empty program and has 3 to 15 commands. Every answer is compared exactly, so end with commands that show the state. Write only what the requirement texts settle beyond doubt; when two readings are possible, leave it out. Write no expected answers.
- Do not use fields of a later requirement than `since`.

Names must be unique for each pair of since and rule. Finish when the form check passes and you have read your scenarios once more against the requirements. Nobody can answer questions.
