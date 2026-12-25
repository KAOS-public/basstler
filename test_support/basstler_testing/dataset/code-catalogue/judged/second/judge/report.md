# Second judge, commit 05bfd66b

VERDICT: Still not trustworthy as stated: ordinary code gets "nothing seen ... complete" for functions that delete files or print, and assumed facts are still false, so claims (a) and (b) fall; only the run table (c) holds.

Programs are in judge2/repo, repo2 to repo6 and min (expectations are the docstrings, written before asking; repo4 by a header line). All faults below were confirmed by running the program, except (a) on basstler, traced by hand.
## Claim (b): "a function in neither list is one it does not hold for" - FALLS
B1. A context manager used as a decorator. The function itself says nothing seen, "complete: no faults"; `noisy()` prints.
    @contextlib.contextmanager
    def noisy(): print("in"); yield
    @noisy()
    def quiet_looking(): pass
  Same with a ContextDecorator class, and with a plain `@wrap` decorator that deletes a file. Callers get "decorated" (open); the decorated function, `reaches` and `not changes(outside)` stay silent.
B2. A generator or `map` kept in a field, a parameter or a default, then looped over. Nothing seen, nothing open, in the loop AND in the whole chain above it.
    def numbers(): print("n"); yield 1
    class Box:
        def __init__(self, inner): self.inner = inner
        def drain(self):
            for _ in self.inner: pass
    def use_box(): Box(numbers()).drain()      # prints; "not changes(outside)" lists it
  Also `take(Plain())`, `def f(items: Iterable = numbers())`, and `self.work = map(os.remove, paths)` looped in a method.
  The first cases can be excused by "operations are plain" (listed on most of them). The `map` one and B1 cannot.
B3. Replacing interpreter state is not told as interpreter: `sys.path = []`, `sys.stdout = io.StringIO()`, `os.environ = {}` are told as a field of a module. `changes(interpreter)` / `changes(environment)` do not list them and `not changes(outside)` does. `changes(module_state)` does.
## Claim (a): "an assumed fact can happen if its assumptions hold" - FALLS
A1. basstler, UndeclaredDistribution: now 1,442 functions (1,163 assumed, 279 unknown, 394 outside tests), not the 723 the page says. 10 taken at random (seed 99): 10 of 10 FALSE.
  All end in `PackageMap.__getitem__`: 8 through `self.responses[path]` of a test fake (annotated Mapping[str, Any]), 1 through `module.positions[statement]`, 1 through `declared[WorkflowKey.GROUP]` (Mapping[str, Any]).
  PackageMap is a Mapping[Distribution, ...]; Mapping's key type is invariant, so it cannot be passed there "if annotations hold". Smallest:
    class Color(StrEnum): RED = "red"
    class Table(Mapping[Color, int]):
        def __getitem__(self, key): raise Missing
        ...
    def read(d: Mapping[str, Any]): return d["a"]      # "raises Missing (assumed)"
A2. `unused = (os.remove(p) for p in ["a"])` -> "changes files (assumed: branches are taken)". The file is never removed.
A3. `Remove().run()` where `Both(Remove, Say)` exists and `Remove.run` calls `super().run()` -> "streams (assumed)". The object is created right there, so the page's own exception should apply.
A4. `Built.build()` with `return cls()` -> told what subclass `Loud.__init__` prints.
NoneType: fixed (0 functions on basstler).
## Proved
F1. `os._exit(0); print("x")` -> print is "proved". No step raises, and it happens in no run. Same after a call that loops forever. No other false proved fact found.
## Claim (c): table of real runs - HOLDS
`measure/table.py fixed/*.final` gives every count in the table and in the text under it (16,223/17/207; 14,859 of 14,885; 46 of 47; 19,048/24,572; 944/26,757; 13,041/1/11). Seconds column not re-checked.
## Another statement that is off
"About eight minutes on basstler": loading the facts took 1,703 s (28 min), 4.4 GB of memory. One other single-threaded job ran at the same time on 4 cores, so this is not a clean measurement; measure it again.
## Held up well
- os.environ and open files passed under Any, object, *args, **kwargs, defaults, tuples, dicts, zip, match, with: told or left open. Nothing silent found.
- Callbacks (map, re.sub, object_hook, groupby, iter, TABLE[name](), registries), dunder methods (eq, hash, repr, fspath, lt, bool, add), descriptors, properties, __set_name__, context managers in `with`, except/except*: right or open.
- Short answer: I saw nothing dropped but the result's sources, which its footer says; its grouping merge lost nothing on basstler.
## Counts (my expectations: 301 statements asked with the comparing script)
- Right 210. Don't know 70.
- Wrong silent miss: 14 (B1: 4, B2: 8, B3: 2). Two more differences were not the tool's fault (my error on except*; an effect told of the caller by design).
- Wrong false assumed: 4 (lazy expression, returned `map`, super(), cls()); one more difference was my error. Plus 10 of 10 sampled on basstler.
- False proved: 2 functions, one cause (F1, from the compact output, not in the 301).
## The ten questions on basstler (my judgement; found / undecided)
| Question | Better | Note |
| Who can post to GitHub | tool | 176 (42 outside tests) / 6,706 |
| Who reaches GitCommandRunner.abandon | tool, slightly | 73 (7) |
| Which functions write files | tool for indirect, search for direct | 1,710, only 197 outside tests |
| Which change nothing | tool only | 3,776; with holes B1-B3 |
| What raises GitCommandFailed | tool, noisy | 1,308; not verified |
| What changes used_as_values | search (5 lines) | 0 / 7,201 |
| What uses the network | search | 0 / 7,403 |
| What raises UndeclaredDistribution | search (1 raise line) | tool wrong |
| What reads the environment | search | 2,988 |
| What can PlanSitePublication.run change | neither | 2,869 lines detailed, 305 short |
No change in who wins since the first judge. The print-callback hole he found is closed.
## MUST FIX (false or silent)
1. A decorated function must tell the decorator's effects, or say it is open (B1).
2. A lazy object that leaves sight (field, parameter, default) must leave its consumer open (B2).
3. Mapping/protocol resolution must respect type arguments (A1); then recount the 1,442.
4. A generator, `map` or expression must not charge effects when nothing consumes it (A2).
5. Rebinding sys.* and os.environ is a change of that part of the world (B3).
6. super() and cls() on a known class must use that class (A3, A4).
7. Nothing after os._exit is proved; change the definition or the fact (F1).
Also correct "723" and "eight minutes" on the page.
Nice to have: short answers that rank (files, processes, network first; test code apart), fewer "something held by ..." names, saved facts.
## Present limits
Slow (tens of minutes per question, read again each time); 1,500 to 2,800 non-test functions undecided on every query, so "no" is rarely obtained; five libraries block most; assumed exceptions are mostly noise (the runs showed 944 of 26,757); test fakes leak into production answers.
## The best such a tool could be
Reachable: sound "may" answers for typed, plain code; exact chains for who calls, writes, raises; quick answers from a saved index updated per changed file; honest "open" at every library it has no description of.
Never from source alone: which branch runs or which value a condition has, whether a loop ends, what eval, getattr by computed name, monkeypatching, plugins or unread native code do. So "assumed" can never mean "will happen", and "no effect" always rests on assumptions.
## Next improvement (one)
Make one rule for everything that runs later than it is written (generator, map, expression, decorator wrapper, stored callable): follow it, and where it leaves sight mark the consumer open. It removes 12 of the 14 silent misses. Silence is the one fault a user cannot notice.
## Forecast
8 percent that a developer uses it every week. It would rise to about 30 with: answers in seconds from a saved index, a short ranked answer without test code, pydantic and the other blockers described, and a review use such as "what new effects does this change add". It falls if users find one silent miss on their own code.
## Not checked
PyCG/pyan table, sizes of answers ("31 / 236 lines"), the five-library sentence, the first judge's 40 programs and the 20 new ones, the real runs themselves, the tests of the tool, the command line entry points (I used the question classes they call), and a type checker's opinion on A1. No permission was denied. Nothing in /home/user/basstler was changed.
