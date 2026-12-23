# What the functions of a commit do

basstler reads what every function of a commit calls, reads, changes and raises, from
the source alone. Nothing is imported or run. Two commands answer questions from it:

```bash
basstler code-questions effects <function> --commit <commit>
basstler code-questions functions "<condition>" --commit <commit>
```

`effects` describes one function. `functions` lists every function a condition holds
for. The functions are read again for each question, which takes between 3 and 55
seconds for every 10,000 lines of the commit: about six minutes on basstler itself.

## What is told of a function

| Part | What it lists |
|---|---|
| calls | The functions it calls itself. |
| reads | Fields, module values, and parts of the outside world. |
| changes | Arguments, its own object, module values, and parts of the outside world. |
| raises | The classes of the exceptions that can leave it. |
| result | What can decide what it returns. |
| open steps | The steps whose code is unknown, each with the reason. |

Reads, changes and exceptions include those of everything it calls. Each fact names its
line, the call it comes through, and how certain it is.

The parts of the outside world are `files`, `environment`, `streams`, `network`,
`processes`, `clock`, `randomness` and `interpreter`.

A file with `if __name__ == "__main__":` is told of twice: at line 0 what importing it does,
and at the line of that `if` what starting it as a program does.

## How certain a fact is

- *Proved*: it happens in every run of the function in which no step raises before it.
- *Assumed*: it can happen, if the named assumptions hold.
- *Unknown*: the source does not decide it.

"Can" means that a path in the source leads there, taking every condition on the way as
able to turn out either way. The assumptions are:

| Assumption | What it takes for granted |
|---|---|
| annotations hold | A value is what its annotation says. |
| subclasses are known | No class outside the commit overrides the method. |
| assignments are known | A field without an annotation holds only what the commit puts there. |
| library is described | The standard library does what basstler's description says. |
| operations are plain | An operator, loop, conversion, comparison or attribute access on a value of unknown class runs no code of the commit. |
| branches are taken | Each condition on the way there can turn out as needed. |
| no faults | No step fails for a wrong type, a missing name, or a lack of memory. |

A step calling code outside the commit and the described standard library is open. Of
other libraries only krrood's base class for exceptions is described. Every function
that calls one with an open step is open too. Nothing is concluded from silence
there: "does not change files" is then undecided, not true.

## Asking

A condition is one word with what it is about in brackets. Conditions are joined with
`and`, `or`, `not` and brackets.

| Condition | True where |
|---|---|
| `calls(function)` | it can call that function itself |
| `reaches(function)` | it can call that function, itself or through others |
| `reads(what)` | it can read that, itself or through others |
| `changes(what)` | it can change that, itself or through others |
| `raises(exception)` | an exception of that class, or of one inheriting from it, can leave it |
| `result_from(what)` | that can decide what it returns |
| `within(name)` | it is that function, or in that module or class |

`what` is one of:

- `anything`, `outside`, or one part of the outside world, such as `files`;
- `arguments`, `own_object` or `module_state`;
- the full dotted path of a field, a value, a class or a module;
- `'argument name'`, one argument by its name, with the quotes.

Some questions a person asks, and how to write them:

| Question | Condition |
|---|---|
| What can this function change? | `effects package.module.function` |
| Who reaches this function? | `functions "reaches(package.module.function)"` |
| Which functions have no effect outside themselves? | `functions "not changes(anything)"` |
| What can raise this exception? | `functions "raises(package.exceptions.Refused)"` |
| Which inputs can reach this function's result? | `effects package.module.function` |
| Which results depend on the environment? | `functions "result_from(environment)"` |
| Which functions write files without handling the failure? | `functions "changes(files) and raises(OSError)"` |

An answer has two lists: the functions it surely holds for under the assumptions named,
and those left undecided with the step that leaves them so. A function in neither list
is one it does not hold for.

The conditions become queries of EQL, krrood's query language. EQL knows true and false
only, so each condition gives two queries: where it surely holds, and where it may.

## What it does not tell

- What the source does not name. A function replaced while the program runs, by a test
  for example, is not seen.
- Failures almost any step can have: `TypeError`, `AttributeError`, `NameError`, a lack
  of memory, too deep recursion, an interruption.
- Which value a condition has. A branch never taken is still told as one that can be.
- Special methods that only compute, such as `int.__add__`, are not listed as calls.
- Remembering a result, as `functools.cache` does, is not told as a change.
- Exceptions thrown into a generator from outside it, by closing it for example.
- Changes to an object put more than two collections deep: those are unknown.
- When Python deletes an object. What its `__del__` does is told of the function creating
  the object, as unknown.
- That an exception or the time a step takes says something of a result.
- Code a method of Python's file classes runs when Python closes a forgotten file.
- Code run by registering a class with `ABCMeta.register`, or by a `weakref` callback.
- What inherits from a class only because `ABCMeta.register` says so.
- That an object held by one thing is also held by another. A change of something a class
  or an argument holds is told of that holder, and stays undecided for every other name.
- Names a star import brings, and modules imported from a directory no `pyproject.toml`
  declares: they are unknown.

## How it compares with real runs

The test suites of basstler and of eight public projects ran under a tracer, and each
call, exception and change of an argument the tracer saw was looked up in the facts.
The facts are those of commit `56a9198a`; the basstler that was run and read is commit
`ce65c7f7`.

| Project | Calls seen | Missed | Assumption broken | Exceptions seen | Missed | Assumption broken | Argument changes seen | Missed | Assumption broken | Seconds for 10,000 lines |
|---|---|---|---|---|---|---|---|---|---|---|
| h11 | 537 | 0 | 0 | 44 | 0 | 0 | 123 | 0 | 0 | 23 |
| click | 4,201 | 8 | 7 | 260 | 0 | 0 | 746 | 0 | 1 | 14 |
| packaging | 4,599 | 1 | 110 | 192 | 0 | 2 | 510 | 0 | 4 | 9 |
| itsdangerous | 234 | 0 | 0 | 22 | 0 | 0 | 35 | 0 | 0 | 3 |
| idna | 1,271 | 0 | 0 | 117 | 0 | 0 | 70 | 0 | 0 | 11 |
| tomlkit | 2,380 | 0 | 50 | 139 | 0 | 1 | 334 | 0 | 0 | 16 |
| jinja2 | 3,263 | 4 | 41 | 200 | 0 | 3 | 793 | 0 | 4 | 54 |
| more-itertools | 2,180 | 1 | 94 | 328 | 0 | 12 | 176 | 0 | 9 | 5 |
| basstler | 27,311 | 3 | 272 | 374 | 0 | 1 | 4,943 | 0 | 235 | 16 |

"Missed" means the facts said nothing, not even that a step is open. "Assumption broken"
means the facts rest on "operations are plain", and an operator or a loop did run code of
the commit. Functions a test puts in place of others are not counted. Neither are calls
that code outside the commit makes, such as a test runner calling a test: of 21,326 of
those, 17 were missed and 701 broke the assumption.

The misses in click come from tests replacing `sys.stdin` and from Python closing
forgotten files. Those in jinja2 come from an annotation that is not true and from
`weakref`. In two of the three misses in basstler, a test gives a function an object its
annotation does not allow. In the third, a test replaces a method with a function of its
own.

One quarter of the tests of basstler's own `basstler` package did not finish under the
tracer. Its tests that need a browser did not run, and 15 tests of the owner's words
failed in this environment.

Every call told as proved was looked for in the runs too. Of 14,880 such calls in
functions that ran, 26 were not seen, and of 47 exceptions told as proved, one. In each
case a test had replaced something, or an earlier step raised.

The price is silence. Something is left open in 60 to 80 of 100 functions, and in 99 of
100 in idna. On basstler most open steps come from five libraries: pydantic, PyYAML,
jinja2, rustworkx and `urllib.request` of the standard library.

## How it compares with other tools

PyCG and pyan list calls only. The 3,234 calls seen in the tests of h11, click,
packaging, jinja2 and more-itertools, between named functions of each package, were
looked up in all three:

| Tool | Found | Said to be open | Assumption broken | Missed |
|---|---|---|---|---|
| basstler | 2,789 | 328 | 117 | 0 |
| PyCG | 2,946 | 112 | - | 176 |
| pyan | 1,880 | 0 | - | 1,354 |

PyCG finds more calls and is about ten times faster. It does not say where it misses
some, and tells nothing of changes and exceptions.

## Next step

Describe the libraries that leave the most steps open, starting with pydantic, in
`library.toml`.
