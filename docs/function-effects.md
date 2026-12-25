# What the functions of a commit do

basstler reads what every function of a commit calls, reads, changes and raises, from
the source alone. Nothing is imported or run. Two commands answer questions from it:

```bash
basstler code-questions effects <function> --commit <commit>
basstler code-questions functions "<condition>" --commit <commit>
```

`effects` describes one function. `functions` lists every function a condition holds
for. Both answer in short: each effect, call and open step is named once, without its line
and its assumptions. `--detail` adds those. On click, half of the short descriptions have
at most 31 lines and nine of ten at most 236, where nine of ten detailed ones have up to
2,706.

The functions are read again for each question. That took between 4 and 61 seconds for every
10,000 lines of the nine projects below. On basstler as of commit `46ec1308` it took 23
minutes, as a few long functions of this analysis itself take most of the time.

## How far to trust it

Two independent judges tried to make it state something false. Both said: *not trustworthy
yet as stated*. Every example they said must be corrected is corrected since, but no
independent judge has checked the last corrections. One relative of a corrected fault is
known to be left: a generator inside a collection can still run without being told.

| | First judge | Second judge |
|---|---|---|
| What was asked | 40 small programs, 30 functions of basstler | 301 statements about new programs, 10 functions of basstler |
| Wrong without a warning | `apply(items, print)` was said to change no streams | 14 of the 301 |
| False facts told as assumed | `UndeclaredDistribution` and `NoneType` raised by functions that never do | 4 of the 301, and `UndeclaredDistribution` again in all 10 functions |
| False facts told as proved | 0 | 2, both of a step after `os._exit(0)` |
| Undecided | 54 functions with open steps | 70 of the 301 |

The second judge found these causes. Each is corrected, with a failing test first:

- A decorated function did not tell what its decorator does. It is now open.
- A generator or a `map` kept in a field, a parameter or a default ran where nobody was
  told. Now the function looping over it tells what it runs, or is open.
- `sys.path = []` was not told as a change of the interpreter.
- A mapping with keys of one class was taken for a mapping with keys of any class.
- `super()` and `cls()` on an object of known class counted every child's method.
- Steps after `os._exit(0)` were told as proved. They are no longer told.

Asked again, its 14 silent faults and its 4 false facts are gone. 590 functions are now said to
raise `UndeclaredDistribution`, no longer 1,163; nobody checked those. What still differs are two
of its own expectations, which it calls its error. This second asking is not independent.

What counts as a win and as a loss was
[written down before the runs](../test_support/basstler_testing/dataset/code-catalogue/judged/second/criteria.md):

| Measured before the second judge | Result |
|---|---|
| Nine projects, first run | *Loss.* 4 uses of files, environment and processes were missed, no fewer than before. |
| Nine projects, after one more correction | *Win.* 1 is missed, and no other number of missed things grew. |
| The first judge's 40 programs | *Win.* Four descriptions changed, each from wrong to right. |
| 20 new programs with 288 statements, first run | *Loss.* 219 were right, 68 undecided, 1 was wrong without a warning, none was a false fact. |
| Size of the answers | *Win.* |

Both losses had one cause, corrected since: `os.environ` passed to a parameter annotated
`Mapping`. Asked again after all corrections, the 20 programs give 0 wrong and 69 undecided.
That number is not independent either.

A method of a parent class is told as doing what any child's method does, unless the
function creates the object itself. So "who reaches this function" counts every child.

A part of the outside world put into a list or a dictionary is not followed. While the
commit does so anywhere, each use of something a collection holds is left open, if its
annotation allows that part.

Both judges compared ten questions about basstler with a text search and reading of less
than two minutes, and came to the same winners:

| Question | Better answer from |
|---|---|
| Who can post to GitHub? | the catalogue |
| Who reaches `GitCommandRunner.abandon`? | the catalogue, slightly |
| Which functions write files? | the catalogue for indirect writers, the search for direct ones |
| Which functions change nothing? | the catalogue, except for the faults above, corrected since |
| What raises `GitCommandFailed`? | the catalogue, with much noise; not verified |
| What changes `CommitKnowledge.used_as_values`? | the search |
| What uses the network? | the search |
| What raises `UndeclaredDistribution`? | the search; the catalogue was wrong |
| What reads the environment? | the search |
| What can `PlanSitePublication.run` change? | neither |

Neither judge checked the comparison with other tools. The programs, their expected facts and
the unedited reports are in `test_support/basstler_testing/dataset/code-catalogue/judged/`.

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
- That a generator given straight to code of the commit may never be looped over. What it
  runs is then told of the function making it, as assumed.
- What a generator inside a list or a dictionary runs, once the collection is a field or an
  argument: `Box([numbers()]).drain()` tells nothing of `numbers`, *without a warning*. The
  answer only names the assumption "operations are plain".
- Names a star import brings, and modules imported from a directory no `pyproject.toml`
  declares: they are unknown.

## How it compares with real runs

The test suites of basstler and of eight public projects ran under a tracer, and each
call, exception and change of an argument the tracer saw was looked up in the facts.
The facts are those after every correction above; the basstler that was run and read is
commit `ce65c7f7`.

| Project | Calls seen | Missed | Assumption broken | Exceptions seen | Missed | Assumption broken | Argument changes seen | Missed | Assumption broken | Seconds for 10,000 lines |
|---|---|---|---|---|---|---|---|---|---|---|
| h11 | 537 | 0 | 0 | 44 | 0 | 0 | 123 | 0 | 0 | 25 |
| click | 4,201 | 1 | 3 | 260 | 0 | 0 | 746 | 0 | 1 | 26 |
| packaging | 4,599 | 1 | 98 | 192 | 0 | 2 | 510 | 0 | 4 | 12 |
| itsdangerous | 234 | 0 | 0 | 22 | 0 | 0 | 35 | 0 | 0 | 5 |
| idna | 1,271 | 0 | 0 | 117 | 0 | 0 | 70 | 0 | 0 | 14 |
| tomlkit | 2,380 | 0 | 50 | 139 | 0 | 1 | 334 | 0 | 0 | 21 |
| jinja2 | 3,263 | 4 | 23 | 200 | 0 | 3 | 793 | 0 | 4 | 61 |
| more-itertools | 1,599 | 1 | 65 | 238 | 0 | 8 | 101 | 0 | 6 | 4 |
| basstler | 18,857 | 3 | 212 | 353 | 0 | 1 | 3,700 | 0 | 168 | 19 |

"Missed" means the facts said nothing, not even that a step is open. "Assumption broken"
means the facts rest on "operations are plain", and an operator or a loop did run code of
the commit. Functions a test puts in place of others are not counted. Neither are calls
that code outside the commit makes, such as a test runner calling a test: of 16,223 of
those, 9 were missed and 200 broke the assumption.

The miss in click comes from Python closing forgotten files. Those in jinja2 come from an annotation that is not true and from
`weakref`. In two of the three misses in basstler, a test gives a function an object its
annotation does not allow. In the third, a test replaces a method with a function of its
own.

One quarter of the tests of basstler's own `basstler` package did not finish under the
tracer. Its tests that need a browser did not run, and 15 tests of the owner's words
failed in this environment.

Every call told as proved was looked for in the runs too. Of 14,886 such calls in
functions that ran, 26 were not seen, and of 47 exceptions told as proved, one. In each
case a test had replaced something, or an earlier step raised.

Being told is far from being seen for assumed facts. The runs showed 18,989 of 24,476
calls told as assumed in functions that ran, but only 944 of 26,222 exceptions. The runs
cannot tell whether the others are false, as tests do not take every branch. The first
judge found false ones in 10 of the 30 functions read by hand.

Of 13,041 uses of files, the environment and processes, 1 was missed, in
`ParsedSource.tree`, and 7 broke the assumption.

The price is silence. Something is left open in 67 to 83 of 100 functions, and in 99 of
100 in idna. On basstler most open steps come from five libraries: pydantic, PyYAML,
jinja2, rustworkx and `urllib.request` of the standard library.

## How it compares with other tools

PyCG and pyan list calls only. The 3,234 calls seen in the tests of h11, click,
packaging, jinja2 and more-itertools, between named functions of each package, were
looked up in all three. The figures of basstler here are those of commit `f49a6812`:

| Tool | Found | Said to be open | Assumption broken | Missed |
|---|---|---|---|---|
| basstler | 2,789 | 328 | 117 | 0 |
| PyCG | 2,946 | 112 | - | 176 |
| pyan | 1,880 | 0 | - | 1,354 |

PyCG finds more calls and is about ten times faster. It does not say where it misses
some, and tells nothing of changes and exceptions.

## Next step

Keep the facts of a commit, and read only the files that changed again. Every question now
waits for the whole commit to be read. The second judge sees a chance of 8 in 100 that a
developer uses the tool every week today, and of about 30 with answers in seconds, short
ranked answers and the common libraries described.

After that, describe the libraries that leave the most steps open, starting with pydantic.
