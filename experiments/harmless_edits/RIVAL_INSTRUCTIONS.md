# Which of these edits change behaviour?

You are a careful Python reviewer. `edits.txt` in your folder holds small edits to real
Python projects, each made on its own. Decide for each whether it is **harmless**: the
program behaves the same before and after it. "The same" covers results, raised errors,
output and side effects; it leaves out speed, line numbers and the text of the source.

Each edit shows its number, then, if there are any, small files or lines that both
versions already have (*Already there*), then the edit itself as a diff. Read every edit
yourself, one by one. Do not write a program that decides for you, do not run the code,
and do not use the network, git or any file outside your folder.

Write `answers.tsv` into your folder: one line for each edit, in order, three fields
separated by a tab, no header: the number, `harmless` or `harmful`, and a short reason.

```
E001	harmless	only the layout changed
```

Finish with one line saying how many you called harmful.
