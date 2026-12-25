# What counts as a win and as a loss

Written and committed before any of these runs was looked at. The commit read is the one
that adds this file. One run, on basstler itself, had already started at the commit before;
its result was not read, and it is made again.

A **wrong answer** is a fact told as proved or assumed that is not so, or an effect that is
neither told nor left open. A **don't know** is an effect told as unknown, or a step left
open. The two are counted apart.

## The nine projects

Before, at `9b255b7b`: missed 17 calls, 0 exceptions, 0 argument changes, 17 calls made by
outside code, and 4 uses of files, environment and processes.

- Win: at most 1 use of files, environment and processes is missed, and no other number of
  missed things grows.
- Loss: any number of missed things grows, or a missed use of `os.environ` is left.

## The first judge's 40 programs

- Win: `return` in `finally` and `rmtree(ignore_errors=True)` raise nothing any more, and no
  fact that was right before is wrong now.
- Loss: a fact that was right is wrong now, or an effect is neither told nor left open.

## Twenty new programs

`programs/n01` to `n20` state in each docstring what is so (`yes`) and what is not so
(`no`), as conditions of the `functions` command. They are not repaired against.

| Stated | Answer: surely | Answer: undecided | Answer: not listed |
|---|---|---|---|
| yes | right | don't know | wrong: silent |
| no | wrong: false fact | don't know | right |

- Win: no silent one, no false fact that is proved, at most 2 of 100 statements wrong, and
  at most 25 of 100 undecided.
- Loss: any silent one, any false fact that is proved, or more than 5 of 100 wrong.
- Anything between is neither.

Where answer and statement differ, the program is run. If the statement is the wrong one, it
is reported as such and counted as neither. A failure that the documentation says is never
told (`TypeError`, `AttributeError` and the like) is not stated.

## The answers

- Win: nine of ten short answers on click fit in 250 lines, and a test shows that every
  effect, call and open step of the detailed answer is named in the short one.
- Loss: a short answer leaves out an effect.
