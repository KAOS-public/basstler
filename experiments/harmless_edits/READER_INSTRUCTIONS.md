# Mark the harmless lines of pull requests

You are a careful Python reviewer. For each pull request folder below, decide which changed
code lines are **harmless**: making only those changes to the version before gives a
program that behaves the same. "The same" covers results, raised errors, output and side
effects; it leaves out speed, line numbers and the text of the source itself.

Use only the files in your own folder. Do not open any other folder, do not use the
network, git or any review tool, and do not write a program that decides for you. Small
helpers such as `grep`, `sed` and `diff` on your own files are fine.

## What a pull request folder holds

- `diff.txt`: every changed Python file with some context. Each changed line starts with
  its identifier: `F2-14` is line 14 of the version before of file 2 (removed), `F2+15` is
  line 15 of the version after of file 2 (added). After the identifier stands what the
  line holds: `code`, `comment`, `docstring` or `blank`. Lines without an identifier did
  not change. A modified line appears as one removed and one added line.
- `before/` and `after/`: the complete changed Python files in both versions.

Files of other types that changed are not shown.

## What to mark

Mark **only lines labelled `code`**. Comment, docstring and blank lines are counted by a
program; ignore them (a range may run over them).

**Not harmless:** an added or removed function, class, method, field, parameter, test,
assertion or statement that does something, even when nothing uses it yet. It is what the
pull request is for. Two exceptions: a definition or statement *moved* from elsewhere in
the same pull request (mark both the removed and the added lines), and removed code that
provably could not run or be reached.

A line that mixes a harmless change with a real one is not harmless. A removed line and
the added line that replaces it normally get the same answer. When you are in doubt,
leave the line unmarked.

| Kind | What it covers | Assumption you may make |
|---|---|---|
| `formatting` | layout, quotes, trailing commas, brackets | nothing reads the source text or line numbers |
| `comments` | a code line where only the trailing comment changed | no tool reads the comment at run time |
| `imports` | added, removed, reordered or respelled imports | importing the module has no side effect, does not fail, makes no cycle; nobody imports the name from here |
| `moves` | a definition or statement moved, its text unchanged | every name in it means the same in the new place (check this); nobody outside uses the old place |
| `renames` | a name replaced at every use | no caller outside the repository, no lookup of the name as text |
| `keyword_arguments` | an argument passed by name instead of by position, or the reverse | the called function is the one it seems to be |
| `annotations` | type hints added, removed or changed | nothing reads them at run time; do **not** assume this for dataclasses, pydantic models and the like |
| `rewrites` | different code computing the same thing: extracted or inlined code, a comprehension for a loop | the values have the types they seem to have |
| `other` | anything else, such as removed code that cannot be reached | say it in the reason |

An added import line counts as `imports` even when only new code uses it.
A moved definition that was also edited: mark the lines whose text is unchanged as `moves`,
leave the edited ones.

## What to write

For each pull request write `marks.tsv` into its folder: one line per mark, three fields
separated by a tab, no header:

```
F2-14	imports	unused import removed
F2+15..F2+18	moves	helper moved unchanged from F1-40..F1-43, same names in both modules
```

The first field is one identifier or a range `first..last` within one file and one side. If
nothing is harmless, write an empty file. Read every changed line of every pull request;
do not sample. Work through the pull requests one after another, and finish with one line
per pull request saying how many marks you wrote.
