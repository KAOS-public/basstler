"""Writes tests.jsonl; every expected answer is worked out by hand from requirements.md."""
import json

tests = []


def ok(args, text, out):
    return args, text, 0, out


def bad(args, text, out, code=1):
    return args, text, code, "error: " + out


def arg(args, out, text="b!d 5"):
    """A fault in the arguments, by default with a faulty text, which it goes before."""
    return bad(args, text, out, 2)


def T(name, since, rule, *calls, until=None):
    row = {"name": name, "since": since}
    if until:
        row["until"] = until
    row["rule"] = rule
    row["calls"] = [{"args": c[0].split(), "stdin": c[1]} for c in calls]
    row["expect"] = [{"code": c[2], "out": c[3]} for c in calls]
    assert 1 <= len(calls) <= 12, name
    tests.append(row)


# %% 1 plan
T("example: dependency on a later line", 1, 1, ok("plan", "paint 20 build\nbuild 30\n", "0 30 build\n30 50 paint"))
T("texts without jobs print nothing", 1, 1, ok("plan", "", ""), ok("plan", "\n   \n\n", ""))
T("free worker takes first job in the text", 1, 1, ok("plan", "c 5\na 30\nb 10\n", "0 5 c\n5 35 a\n35 45 b"), until=14)
T("text order before long chains count", 1, 1, ok("plan", "sweep 25\nbuild 10\npaint 20 build\n", "0 25 sweep\n25 35 build\n35 55 paint"), until=14)
T("job that became possible goes before later one", 1, 1, ok("plan", "late 10 base\nbase 5\nother 7\n", "0 5 base\n5 15 late\n15 22 other"))
T("spaces, leading zeros and repeated dependency", 1, 1, ok("plan", "  a-1   5  \n 0_B 007 a-1   a-1 \n", "0 5 a-1\n5 12 0_B"))
T("longest length and no line end at the end", 1, 1, ok("plan", "x 99999\ny 1 x", "0 99999 x\n99999 100000 y"))
T("job waits for all of its dependencies", 1, 1, ok("plan", "d 4 c b\nc 3 a\nb 2 a\na 1\n", "0 1 a\n1 4 c\n4 6 b\n6 10 d"))

# %% 2 faults
T("command faults go before faults in the text", 2, 2, arg("", "no command"), arg("go", "unknown command go"), arg("go x", "unknown command go"),
  arg("plan x y", "unexpected argument x"))
T("option word before options exist is one argument too many", 2, 2, arg("plan --fast", "unexpected argument --fast"), until=3)
T("bad names of jobs and dependencies", 2, 2, bad("plan", "-a 5", "line 1: bad name -a"), bad("plan", "_a 5", "line 1: bad name _a"),
  bad("plan", "a 5\nb 5 a b.c", "line 2: bad name b.c"), bad("plan", "abcdefghijklmnopqrstu 5", "line 1: bad name abcdefghijklmnopqrstu"),
  ok("plan", "abcdefghijklmnopqrst 5", "0 5 abcdefghijklmnopqrst"), bad("plan", "a=b 5", "line 1: bad name a=b"))
T("blank lines are counted", 2, 2, bad("plan", "\n  \na 5\n\nb x\n", "line 5: bad length x"))
T("duplicate job stands left of its bad length", 2, 2, bad("plan", "a 5\nb 5\na 6\n", "line 3: duplicate job a"), bad("plan", "a 5\na x\n", "line 2: duplicate job a"))
T("missing length stands after the bad name", 2, 2, bad("plan", "a 5\nb\n", "line 2: no length"), bad("plan", "b!\n", "line 1: bad name b!"))
T("bad lengths", 2, 2, *[bad("plan", f"a {w}\n", f"line 1: bad length {w}") for w in ("0", "00000", "000005", "100000", "-5", "+5", "1.5", "5x", "prio=3")])
T("first faulty line and leftmost word", 2, 2, bad("plan", "a 0 b!d\n", "line 1: bad length 0"), bad("plan", "a 5 b!d\nb 0\n", "line 1: bad name b!d"),
  bad("plan", "a 5 x! y!\n", "line 1: bad name x!"))
T("word with equals sign is a bad name before settings", 2, 2, bad("plan", "a 5 prio=3\n", "line 1: bad name prio=3"), until=5)
T("hours are a bad length before they are introduced", 2, 2, bad("plan", "a 1h\n", "line 1: bad length 1h"), until=6)
T("at sign is a bad name before directives", 2, 2, bad("plan", "@worker Al\n", "line 1: bad name @worker"), until=11)
for command, last in (("summary", 7), ("critical", 13), ("why", 16), ("chart", 19)):
    T(f"{command} is unknown before it is introduced", 2, 2, arg(command, f"unknown command {command}"), until=last)

# %% 3 dependencies
T("unknown job", 3, 3, bad("plan", "a 5\nb 5 a c\n", "line 2: unknown job c"))
T("job with a faulty line still counts as a job", 3, 3, bad("plan", "a 5 b\nb 0\n", "line 2: bad length 0"), bad("plan", "a 5 b\nb\n", "line 2: no length"))
T("unknown job among other faults of the line", 3, 2, bad("plan", "a 5 zz y!\n", "line 1: unknown job zz"), bad("plan", "a 5 y! zz\n", "line 1: bad name y!"),
  bad("plan", "a 0 zz\n", "line 1: bad length 0"), bad("plan", "a 5 zz\nb 0\n", "line 1: unknown job zz"))
T("cycle example and self dependency", 3, 3, bad("plan", "a 5 b\nb 5 c a\nc 5 a\n", "cycle a b a"), bad("plan", "a 5 a\n", "cycle a a"))
T("cycle starts at first job that depends on itself", 3, 3, bad("plan", "s 5\na 5 b\nb 5 c\nc 5 b\n", "cycle b c b"))
T("shortest cycle", 3, 3, bad("plan", "a 1 b c\nb 1 d\nd 1 a\nc 1 a\n", "cycle a c a"))
T("equally short cycles follow the order in the line", 3, 3, bad("plan", "a 1 c b\nb 1 a\nc 1 a\n", "cycle a c a"), bad("plan", "a 1 b\nb 1 d c\nc 1 a\nd 1 a\n", "cycle a b d a"))
T("line fault goes before a cycle", 3, 2, bad("plan", "a 5 a\nb x\n", "line 2: bad length x"))

# %% 4 workers and options
T("two workers", 4, 4, ok("plan --workers 2", "a 30\nb 20\nc 10\nd 5 b\n", "0 30 a 1\n0 20 b 2\n20 30 c 2\n30 35 d 1"))
T("one worker given shows the number", 4, 4, ok("plan --workers 1", "paint 20 build\nbuild 30\n", "0 30 build 1\n30 50 paint 1"), ok("plan", "build 30\n", "0 30 build"))
T("workers without work", 4, 4, ok("plan --workers 99", "a 5\nb 5 a\n", "0 5 a 1\n5 10 b 1"), ok("plan --workers 3", "", ""))
T("faults of options", 4, 4, arg("plan --speed 3", "unknown option --speed"), arg("plan --workers 2 --workers 3", "repeated option --workers"),
  arg("plan --workers", "missing value for --workers"), *[arg(f"plan --workers {v}", "bad value for --workers") for v in ("0", "00", "100", "001", "+1", "-1", "two")])
T("option value may look like an option", 4, 4, arg("plan --workers --workers", "bad value for --workers"), arg("plan --workers --speed", "bad value for --workers"))
T("leftmost faulty argument with options", 4, 2, arg("plan x --speed", "unexpected argument x"), arg("plan --workers 0 x", "bad value for --workers"),
  arg("plan --workers 2 x --workers 3", "unexpected argument x"), arg("plan --workers 2 --workers 0", "repeated option --workers"),
  arg("go --speed", "unknown command go"), arg("--workers 2 plan", "unknown command --workers"), arg("plan --speed x", "unknown option --speed"))
T("clock is an unknown option before it exists", 4, 4, arg("plan --clock 08:00", "unknown option --clock"), until=9)
T("step is an unknown option before it exists", 4, 4, arg("plan --step 5", "unknown option --step"), until=19)

# %% 5 case and comments
T("example with case and comments", 5, 5, ok("plan", "Build 30   # the shell\npaint 20 BUILD#walls\n", "0 30 Build\n30 50 paint"))
T("duplicate in other case is quoted as written", 5, 5, bad("plan", "Build 5\nbuild 6\n", "line 2: duplicate job build"), bad("plan", "build 5\nBUILD 6\n", "line 2: duplicate job BUILD"))
T("cycle prints names as introduced", 5, 5, bad("plan", "Aa 5 BB\nbb 5 aA\n", "cycle Aa bb Aa"), bad("plan", "Aa 5 aa\n", "cycle Aa Aa"))
T("unknown job is quoted as written", 5, 5, bad("plan", "Build 5 Nope\n", "line 1: unknown job Nope"))
T("comment lines are counted, comments cut words", 5, 5, bad("plan", "# only\n  # x b!d\na#b 5\n", "line 3: no length"), ok("plan", "a 5#6\n#\nb 5 A # c!\n", "0 5 a\n5 10 b"),
  bad("plan", "a 5 b!#c\n", "line 1: bad name b!"), ok("plan", "# nothing\n", ""))

# %% 6 priority and settings
T("priority example", 6, 6, ok("plan", "sweep 10\nbuild 30 prio=8\n", "0 30 build\n30 40 sweep"))
T("default priority is 5", 6, 6, ok("plan", "a 10 prio=4\nb 10\nc 10 prio=5\nd 10 prio=6\n", "0 10 d\n10 20 b\n20 30 c\n30 40 a"))
T("setting before and between dependencies", 6, 6, ok("plan", "x 5 prio=1 y z\ny 5\nz 5 prio=9\n", "0 5 z\n5 10 y\n10 15 x"), ok("plan", "x 5 y prio=1 z\ny 5\nz 5 prio=9\n", "0 5 z\n5 10 y\n10 15 x"))
T("priority only counts among jobs that can start", 6, 6, ok("plan", "a 10 prio=0\nb 10 a prio=9\nc 30 prio=3\nd 5\n", "0 5 d\n5 35 c\n35 45 a\n45 55 b"))
T("priority with two workers", 6, 4, ok("plan --workers 2", "a 10\nb 20 prio=9\nc 5 prio=0\n", "0 20 b 1\n0 10 a 2\n10 15 c 2"))
T("unknown settings", 6, 6, *[bad("plan", f"a 5 {w}\n", f"line 1: unknown setting {w}") for w in ("size=3", "Prio=5", "PRIO=5", "=3")],
  bad("plan", "a 5 size=1 size=2\n", "line 1: unknown setting size=1"))
T("bad priorities", 6, 6, *[bad("plan", f"a 5 {w}\n", f"line 1: bad setting {w}") for w in ("prio=10", "prio=", "prio=x", "prio=-1", "prio=5=5", "prio=05")])
T("repeated priority, bad value wins", 6, 6, bad("plan", "a 5 prio=5 prio=5\n", "line 1: repeated setting prio=5"), bad("plan", "a 5 prio=5 prio=12\n", "line 1: bad setting prio=12"))
T("leftmost fault among settings and dependencies", 6, 2, bad("plan", "a 5 prio=3 b!d prio=x\n", "line 1: bad name b!d"), bad("plan", "a 5 zz prio=x\n", "line 1: unknown job zz"),
  bad("plan", "a 5 prio=x zz\n", "line 1: bad setting prio=x"))
T("settings do not disturb the order of dependencies in cycles", 6, 3, bad("plan", "a 1 prio=3 c b\nb 1 a prio=9\nc 1 a\n", "cycle a c a"))
for word, last in (("after=5", 8), ("due=5", 10), ("needs=weld", 12), ("on=1", 17)):
    T(f"{word} is an unknown setting before it is introduced", 6, 6, bad("plan", f"a 5 {word}\n", f"line 1: unknown setting {word}"), until=last)

# %% 7 hours and minutes
T("hours example", 7, 7, ok("plan", "build 1h30m\npaint 45m build\n", "0 90 build\n90 135 paint"))
T("all forms of a length", 7, 7, ok("plan", "a 450m\nb 7h a\nc 7h30m b\nd 0h05m c\ne 1666h39m d\n", "0 450 a\n450 870 b\n870 1320 c\n1320 1325 d\n1325 101324 e"))
T("words that are no length", 7, 7, *[bad("plan", f"a {w}\n", f"line 1: bad length {w}") for w in ("7h30", "1.5h", "30m7h", "1667h", "0h0m", "7h60m", "7H", "5M", "h", "100000m", "0m", "000001h")])

# %% 8 summary
SUMMARY = "build 40\nsweep 20\npaint 20 build\n"
two = "jobs 3\nend 60\nwork 80\nworker 1 busy 60 idle 0\nworker 2 busy 20 idle 40"
T("summary example", 8, 8, ok("summary --workers 2", SUMMARY, two), until=10)
T("summary without workers and without jobs", 8, 8, ok("summary", "a 10\nb 1h\n", "jobs 2\nend 70\nwork 70\nworker 1 busy 70 idle 0"),
  ok("summary", "", "jobs 0\nend 0\nwork 0\nworker 1 busy 0 idle 0"), until=10)

# %% faults with every later command
for command, since in (("summary", 8), ("critical", 14), ("why", 17), ("chart", 20)):
    call = "why a" if command == "why" else command
    T(f"{command}: faults in the arguments", since, 2, arg(f"{call} x", "unexpected argument x"), arg(f"{call} x --speed", "unexpected argument x"), arg(f"{call} --speed x", "unknown option --speed"))
    T(f"{command}: faults of options", since, 4, arg(f"{call} --workers", "missing value for --workers"), arg(f"{call} --workers 0", "bad value for --workers"),
      arg(f"{call} --workers 1 --workers 1", "repeated option --workers"))
    T(f"{command}: faults in lines", since, 2, bad(call, "a 5\n\nb 0\n", "line 3: bad length 0"), bad(call, "a 5\nA 6\n", "line 2: duplicate job A"),
      bad(call, "a 5 prio=x\n", "line 1: bad setting prio=x"), bad(call, "a\n", "line 1: no length"))
    T(f"{command}: impossible dependencies", since, 3, bad(call, "a 5 zz\n", "line 1: unknown job zz"), bad(call, "a 5 b\nB 5 a\n", "cycle a B a"))

# %% 9 earliest start
T("earliest start example", 9, 9, ok("plan", "paint 20 after=1h prio=9\nbuild 50\nsweep 30\nclean 5 paint\n", "0 50 build\n50 80 sweep\n80 100 paint\n100 105 clean"),
  ok("plan", "paint 20 after=1h prio=9\nbuild 50\nclean 5 paint\n", "0 50 build\n60 80 paint\n80 85 clean"))
T("start exactly at the earliest start", 9, 9, ok("plan", "a 10 after=10\nb 10\n", "0 10 b\n10 20 a"), ok("plan", "a 5 after=0\nb 5 after=100 a\n", "0 5 a\n100 105 b"))
T("worker does not hold back", 9, 9, ok("plan", "a 5 after=1 prio=9\nb 100\n", "0 100 b\n100 105 a"))
T("second worker starts a job at its earliest start", 9, 4, ok("plan --workers 2", "a 10\nb 10 after=5\nc 10 b\n", "0 10 a 1\n5 15 b 2\n15 25 c 1"))
T("after in hours", 9, 7, ok("plan", "a 5 after=1h30m\n", "90 95 a"), ok("plan", "a 5 after=0h0m\n", "0 5 a"), ok("plan", "a 5 after=1666h39m\n", "99999 100004 a"),
  *[bad("plan", f"a 5 after={v}\n", f"line 1: bad setting after={v}") for v in ("1666h40m", "7h60m", "7h30", "1H", "1.5h")])
T("due in hours", 11, 7, ok("plan", "a 100 due=1h30m\n", "0 100 a late 10"), ok("plan", "a 5 due=0h0m\n", "0 5 a late 5"), ok("plan", "a 5 due=1666h39m\n", "0 5 a"),
  *[bad("plan", f"a 5 due={v}\n", f"line 1: bad setting due={v}") for v in ("1666h40m", "7h60m", "7h30", "1H")])
for key, since, good, other, wrongs in (("after", 9, "5", "6", ("100000", "", "-1", "x")), ("due", 11, "5", "6", ("100000", "", "-1", "x")),
                                        ("needs", 13, "weld", "cut", ("", "weld,", ",weld", "a,,b", "we!d", "-a")), ("on", 18, "1", "2", ("", "a,b", "b!", "-1"))):
    T(f"rules of every setting: {key}", since, 6, bad("plan", f"a 5 {key}={good} {key}={other}\n", f"line 1: repeated setting {key}={other}"),
      bad("plan", f"a 5 {key}={good} {key}={wrongs[-1]}\n", f"line 1: bad setting {key}={wrongs[-1]}"),
      bad("plan", f"a 5 {key.capitalize()}={good}\n", f"line 1: unknown setting {key.capitalize()}={good}"),
      *[bad("plan", f"a 5 {key}={v}\n", f"line 1: bad setting {key}={v}") for v in wrongs])

# %% 10 clock
T("clock example", 10, 10, ok("plan --clock 22:30", "build 1h\npaint 45 build\n", "22:30 23:30 build\n23:30 00:15+1 paint"))
T("clock over several days", 10, 10, ok("plan --clock 23:59", "a 1\nb 1440 a\nc 1 b\n", "23:59 00:00+1 a\n00:00+1 00:00+2 b\n00:00+2 00:01+2 c"),
  ok("plan --clock 00:00", "a 99999\n", "00:00 10:39+69 a"))
T("clock and workers in both orders", 10, 4, ok("plan --clock 08:00 --workers 1", "a 30\n", "08:00 08:30 a 1"), ok("plan --workers 1 --clock 08:00", "a 30\n", "08:00 08:30 a 1"))
T("bad clocks", 10, 10, *[arg(f"plan --clock {v}", "bad value for --clock") for v in ("8:00", "24:00", "12:60", "08:00+1", "0800", "480", "8h", "08:0")])
T("clock follows the rules of options", 10, 4, arg("plan --clock", "missing value for --clock"), arg("plan --clock --workers 2", "bad value for --clock"),
  arg("plan --clock 08:00 --clock 8", "repeated option --clock"), arg("summary --clock 24:00", "bad value for --clock"))
T("clock with summary", 10, 10, ok("summary --clock 23:30", "a 40\n", "jobs 1\nend 00:10+1\nwork 40\nworker 1 busy 40 idle 0"), until=10)
T("clock leaves words in errors alone", 10, 10, bad("plan --clock 08:00", "a 5 after=1x\n", "line 1: bad setting after=1x"))

# %% 11 due times
T("due example", 11, 11, ok("plan --workers 1", "build 50 due=50\npaint 20 build due=1h\n", "0 50 build 1\n50 70 paint 1 late 10"))
T("due has no influence on the plan", 11, 11, ok("plan", "a 10\nb 10 due=10\n", "0 10 a\n10 20 b late 10"), ok("plan", "a 50 due=20\nb 5 due=55\n", "0 50 a late 30\n50 55 b"))
T("summary ends with the late count", 11, 11, ok("summary --workers 2", SUMMARY, two + "\nlate 0"),
  ok("summary", "a 10 due=9\nb 10 a due=20\nc 10 b due=0\n", "jobs 3\nend 30\nwork 30\nworker 1 busy 30 idle 0\nlate 2"),
  ok("summary", "", "jobs 0\nend 0\nwork 0\nworker 1 busy 0 idle 0\nlate 0"))
T("lateness stays in minutes with a clock", 11, 10, ok("plan --clock 23:30", "a 1h due=30\n", "23:30 00:30+1 a late 30"),
  ok("summary --clock 23:30", "a 1h due=30\n", "jobs 1\nend 00:30+1\nwork 60\nworker 1 busy 60 idle 0\nlate 1"),
  ok("summary --clock 08:00", "", "jobs 0\nend 08:00\nwork 0\nworker 1 busy 0 idle 0\nlate 0"))
T("waiting is idle time in summary", 11, 8, ok("summary --workers 3", "a 10 after=20\nb 5\n",
  "jobs 2\nend 30\nwork 15\nworker 1 busy 15 idle 15\nworker 2 busy 0 idle 30\nworker 3 busy 0 idle 30\nlate 0"))

# %% 12 named workers
NAMED = "@worker Anna\nbuild 40\n@worker Bob\nsweep 20\npaint 20 build\n"
T("named workers in plan and summary", 12, 12, ok("plan", NAMED, "0 40 build Anna\n0 20 sweep Bob\n40 60 paint Anna"),
  ok("summary", NAMED, "jobs 3\nend 60\nwork 80\nworker Anna busy 60 idle 0\nworker Bob busy 20 idle 40\nlate 0"))
T("late follows the name, worker and job share a name", 12, 11, ok("plan", "@worker Al\nal 10 due=4\n", "0 10 al Al late 6"))
T("named workers without jobs", 12, 8, ok("plan", "@worker Al\n", ""), ok("summary", "@worker Al\n", "jobs 0\nend 0\nwork 0\nworker Al busy 0 idle 0\nlate 0"))
T("faults of a worker line", 12, 12, bad("plan", "@Worker Al\n", "line 1: unknown directive @Worker"), bad("plan", "a 5\n@pay Al\n", "line 2: unknown directive @pay"),
  bad("plan", "@workerAl\n", "line 1: unknown directive @workerAl"), bad("plan", "@worker\n", "line 1: no name"), bad("plan", "@worker b!b x\n", "line 1: bad name b!b"),
  bad("plan", "@worker abcdefghijklmnopqrstu\n", "line 1: bad name abcdefghijklmnopqrstu"), bad("plan", "a 5\n@worker Al\n@worker Al\n", "line 3: duplicate worker Al"))
T("word after the worker's name before skills", 12, 12, bad("plan", "@worker Al x y\n", "line 1: unexpected word x"), until=12)
T("pause is an unknown directive before it is introduced", 12, 12, bad("plan", "@pause 5 5\n", "line 1: unknown directive @pause"), until=15)
T("worker names ignore case, comments in worker lines", 12, 5, bad("plan", "@worker Al\n@worker AL\n", "line 2: duplicate worker AL"), bad("plan", "@worker # Al\n", "line 1: no name"),
  ok("plan", "@worker Al#x!\na 5\n", "0 5 a Al"))
T("a worker is not a job to depend on", 12, 3, bad("plan", "@worker Anna\nb 5 Anna\n", "line 2: unknown job Anna"))
T("workers option with worker lines is a fault", 12, 12, bad("plan --workers 2", "@worker Al\na 5\n", "both --workers and @worker"),
  bad("summary --workers 1", "a 5 a\n@worker Al\n", "both --workers and @worker"), bad("plan --workers 1", "@worker Al\na 0\n", "line 2: bad length 0"), until=18)
T("clock with named workers", 12, 10, ok("plan --clock 23:50", "@worker Al\na 10\nb 5 a\n", "23:50 00:00+1 a Al\n00:00+1 00:05+1 b Al"))

# %% 13 skills
SKILLS = "@worker Anna\n@worker Bob weld\nframe 30 needs=weld\nsweep 10\n"
T("skills example", 13, 13, ok("plan", SKILLS, "0 10 sweep Anna\n0 30 frame Bob"))
T("job waits for the skilled worker", 13, 13, ok("plan", "@worker Anna\n@worker Bob weld\nf 30 needs=weld\ng 20 needs=weld prio=9\ns 10\n", "0 10 s Anna\n0 20 g Bob\n20 50 f Bob"))
T("all skills are needed", 13, 13, ok("plan", "@worker A weld\n@worker B cut weld weld\nj 10 needs=weld,cut\nk 5\n", "0 5 k A\n0 10 j B"),
  bad("plan", "@worker A weld\n@worker B cut\nj 10 needs=weld,cut\n", "no worker can do j"))
T("skills ignore case", 13, 5, ok("plan", "@worker A\n@worker B Weld\nj 10 needs=WELD\n", "0 10 j B"), bad("plan", "@worker A\nJob 5 needs=weld\nb 5 JOB\n", "no worker can do Job"))
T("numbered workers have no skills", 13, 13, bad("plan", "a 5\nf 5 needs=weld\ng 5 needs=cut\n", "no worker can do f"), bad("plan --workers 3", "f 5 needs=weld\n", "no worker can do f"))
T("order of faults with skills", 13, 13, bad("plan", "a 5 a\nf 5 needs=weld\n", "no worker can do f"), bad("plan", "f 5 needs=weld\nb 0\n", "line 2: bad length 0"))
T("both workers fault goes before missing skills", 13, 13, bad("plan --workers 1", "@worker A\nf 5 needs=weld\n", "both --workers and @worker"), until=18)
T("bad skills of a worker", 13, 13, bad("plan", "@worker A we!d\n", "line 1: bad name we!d"), bad("plan", "@worker A cut a=b\n", "line 1: bad name a=b"), bad("plan", "@worker A\n@worker a we!d\n", "line 2: duplicate worker a"))

# %% 14 critical
T("critical example", 14, 14, ok("critical", "paint 20 build\nbuild 30\nwire 20 build\ntest 5 wire\n", "build 30\nwire 20\ntest 5\ntotal 55"), ok("critical", "", "total 0"))
T("equal chains follow the text", 14, 14, ok("critical", "a 10\nb 10\nc 5 b\nd 5 a\ne 5 a\n", "a 10\nd 5\ntotal 15"), ok("critical", "z 5 x y\ny 5\nx 5\n", "y 5\nz 5\ntotal 10"))
T("greatest sum of the whole chain", 14, 14, ok("critical", "a 100\nb 10\nc 95 b\nd 1 a\n", "b 10\nc 95\ntotal 105"), ok("critical", "a 10\nb 10 a\nc 10 b\nd 31\n", "d 31\ntotal 31"))
T("settings and workers have no influence on critical", 14, 14, ok("critical --workers 3", "a 10 prio=9 after=100\nb 20 prio=0 due=1\n", "b 20\ntotal 20"))
T("critical shows names as introduced", 14, 5, ok("critical", "Build 30\npaint 20 BUILD # last\n", "Build 30\npaint 20\ntotal 50"))
T("critical shows whole minutes, with a clock too", 14, 10, ok("critical --clock 08:00", "a 1h30m\nb 1h a\n", "a 90\nb 60\ntotal 150"))
T("summary and critical check skills", 14, 2, bad("critical", "f 5 needs=weld\n", "no worker can do f"), bad("summary", "f 5 needs=weld\n", "no worker can do f"),
  bad("critical", "@worker\n", "line 1: no name"))

# %% 15 long chains first
T("long chain example", 15, 15, ok("plan", "sweep 25\nbuild 10\npaint 20 build\n", "0 10 build\n10 35 sweep\n35 55 paint"))
T("equal remaining chains follow the text", 15, 15, ok("plan", "a 10\nb 20\nc 10 a\n", "0 10 a\n10 30 b\n30 40 c"))
T("priority goes before the chain", 15, 15, ok("plan", "a 100\nb 5 prio=6\nc 50 a\n", "0 5 b\n5 105 a\n105 155 c"))
T("settings have no influence on the chain", 15, 15, ok("plan", "a 20\nb 5\nc 30 b prio=0 after=100\n", "0 5 b\n5 25 a\n100 130 c"))
T("chain is the greatest branch, not all following jobs", 15, 15, ok("plan", "a 10\nb 5 a\nc 5 a\nd 16\n", "0 16 d\n16 26 a\n26 31 b\n31 36 c"))
T("chain goes on through several jobs", 15, 15, ok("plan", "s 25\na 5\nb 5 a\nc 20 b\n", "0 5 a\n5 30 s\n30 35 b\n35 55 c"))
CHAINS = "s 25\nt 22\nb 10\np 20 b\n"
T("chains with two workers", 15, 15, ok("plan --workers 2", CHAINS, "0 10 b 1\n0 25 s 2\n10 32 t 1\n25 45 p 2"),
  ok("summary --workers 2", CHAINS, "jobs 4\nend 45\nwork 77\nworker 1 busy 32 idle 13\nworker 2 busy 45 idle 0\nlate 0"))
T("chains with named workers", 15, 15, ok("plan", "@worker A\n@worker B\ns 20\nb 10\np 15 b\n", "0 10 b A\n0 20 s B\n10 25 p A"))

# %% 16 pauses
T("pause example", 16, 16, ok("plan", "build 30\npaint 20 build\n@pause 40 10\n", "0 30 build\n40 50 @pause\n50 70 paint"))
T("job that runs into a pause is passed over", 16, 16, ok("plan", "a 30\nb 10\n@pause 20 10\n", "0 10 b\n20 30 @pause\n30 60 a"))
T("job may end when a pause starts", 16, 16, ok("plan", "a 20\nb 5\n@pause 20 10\n", "0 20 a\n20 30 @pause\n30 35 b"))
T("overlapping pauses", 16, 16, ok("plan", "a 10\nb 10\n@pause 25 10\n@pause 10 20\n@pause 10 5\n", "0 10 a\n10 30 @pause\n10 15 @pause\n25 35 @pause\n35 45 b"))
T("pause not before the end of the last job is not printed", 16, 16, ok("plan", "a 10\n@pause 10 5\n@pause 50 5\n", "0 10 a"), ok("plan", "@pause 0 5\n", ""))
PAUSED = "@pause 10 10\na 10\nb 15\nc 5\n"
T("pause with two workers and in summary", 16, 16, ok("plan --workers 2", PAUSED, "0 10 a 1\n0 5 c 2\n10 20 @pause\n20 35 b 1"),
  ok("summary --workers 2", PAUSED, "jobs 3\nend 35\nwork 30\nworker 1 busy 25 idle 10\nworker 2 busy 5 idle 30\nlate 0"))
T("faults of a pause line", 16, 16, bad("plan", "@pause\n", "line 1: no time"), bad("plan", "@pause x\n", "line 1: bad time x"), bad("plan", "@pause 5\n", "line 1: no length"),
  bad("plan", "@pause 5 0\n", "line 1: bad length 0"), bad("plan", "@pause 5 5 7 8\n", "line 1: unexpected word 7"), bad("plan", "@pause 100000 5\n", "line 1: bad time 100000"),
  bad("plan", "@pause 5 100000\n", "line 1: bad length 100000"), bad("plan", "@pause 5 x y\n", "line 1: bad length x"), bad("plan", "@pauses 5 5\n", "line 1: unknown directive @pauses"))
T("pause in hours", 16, 7, ok("plan", "@pause 1h 1h30m\na 70\n", "60 150 @pause\n150 220 a"), bad("plan", "@pause 1h30 5\n", "line 1: bad time 1h30"),
  bad("plan", "@pause 1666h40m 5\n", "line 1: bad time 1666h40m"), bad("plan", "@pause 0h0m 0h0m\n", "line 1: bad length 0h0m"), bad("plan", "@pause 5 1667h\n", "line 1: bad length 1667h"))
T("comment in a pause line", 16, 5, bad("plan", "@pause 5 # 5\n", "line 1: no length"), ok("plan", "@pause 0 5#x\na 5\n", "0 5 @pause\n5 10 a"))
T("clock with a pause", 16, 10, ok("plan --clock 23:30", "a 30\nb 10\n@pause 30 30\n", "23:30 00:00+1 a\n00:00+1 00:30+1 @pause\n00:30+1 00:40+1 b"))
T("earliest start inside a pause", 16, 9, ok("plan", "a 10 after=15\n@pause 10 20\n", "10 30 @pause\n30 40 a"))
T("pause makes a job late", 16, 11, ok("plan", "@worker Al\na 10 due=15\n@pause 5 10\n", "5 15 @pause\n15 25 a Al late 10"))
T("pause has no influence on critical", 16, 14, ok("critical", "a 10\nb 5 a\n@pause 5 100\n", "a 10\nb 5\ntotal 15"))

# %% 17 why
WHY = "build 30\nwire 20 build\npaint 10 build wire after=1h\nother 30 wire\n"
T("why example", 17, 17, ok("why paint", WHY, "start 80\nbuild ends 30\nwire ends 50\nafter 60\nready 60\ndelay 20"))
T("why without dependencies", 17, 17, ok("why b", "a 10\nb 5\n", "start 10\nready 0\ndelay 10"), ok("why a", "a 5 after=0\n", "start 0\nafter 0\nready 0\ndelay 0"))
T("why lists dependencies as written in the line", 17, 17, ok("why c", "a 5\nb 6\nc 5 a b\n", "start 11\na ends 11\nb ends 6\nready 11\ndelay 0"))
T("why ignores case and prints names as introduced", 17, 5, ok("why PAINT", "Build 30\nPaint 5 BUILD build\n", "start 30\nBuild ends 30\nready 30\ndelay 0"))
T("why with a clock", 17, 10, ok("why paint --clock 23:00", WHY, "start 00:20+1\nbuild ends 23:30\nwire ends 23:50\nafter 00:00+1\nready 00:00+1\ndelay 20"),
  ok("why --clock 23:00 b", "a 10\nb 5\n", "start 23:10\nready 23:00\ndelay 10"))
T("why with options before and after the name", 17, 4, ok("why --workers 2 b", "a 10\nb 5\n", "start 0\nready 0\ndelay 0"), ok("why b --workers 2", "a 10\nb 5\n", "start 0\nready 0\ndelay 0"))
T("missing and second name", 17, 17, arg("why", "no job given"), arg("why --speed", "unknown option --speed"), arg("why --workers 0", "bad value for --workers"),
  arg("why --workers 2", "no job given"), arg("why nope b", "unexpected argument b"))
T("unknown job for why comes after faults in the text", 17, 17, arg("why Nope", "unknown job Nope", "a 5\n"), arg("why a", "unknown job a", ""), arg("why Al", "unknown job Al", "@worker Al\na 5\n"),
  bad("why nope", "a 0\n", "line 1: bad length 0"), bad("why nope", "a 5 a\n", "cycle a a"), bad("why nope", "a 5 needs=x\n", "no worker can do a"))
T("why with a pause", 17, 16, ok("why b", "a 10\nb 5 a\n@pause 10 10\n", "start 20\na ends 10\nready 10\ndelay 10"))
T("why follows long chains first", 17, 15, ok("why sweep", "sweep 25\nbuild 10\npaint 20 build\n", "start 10\nready 0\ndelay 10"))

# %% 18 on
ON = "@worker Anna\n@worker Bob\nsweep 10 on=bob\nbuild 5\n"
T("on example", 18, 18, ok("plan", ON, "0 5 build Anna\n0 10 sweep Bob"))
T("on with numbered workers", 18, 18, ok("plan --workers 3", "a 5 on=2\nb 10\n", "0 10 b 1\n0 5 a 2"), ok("plan", "a 5 on=1\n", "0 5 a"),
  ok("plan --workers 2", "a 10 on=1\nb 8 on=1\nc 3\n", "0 10 a 1\n0 3 c 2\n10 18 b 1"))
T("unknown workers", 18, 18, bad("plan", "a 5 on=2\n", "unknown worker 2"), bad("plan --workers 2", "a 5 on=2\nb 5 on=3\nc 5 on=4\n", "unknown worker 3"),
  bad("plan --workers 2", "a 5 on=01\n", "unknown worker 01"), bad("plan", "@worker Al\na 5 on=1\n", "unknown worker 1"), bad("plan", "@worker Al\na 5 on=CARL\n", "unknown worker CARL"),
  ok("plan", "@worker Al\n@worker 1\na 5 on=1\n", "0 5 a 1"))
T("order of faults with on", 18, 18, bad("plan", "f 5 needs=weld\na 5 a on=9\n", "unknown worker 9"), bad("plan", "a 5 on=9\nb 0\n", "line 2: bad length 0"))
T("both workers fault goes before unknown worker", 18, 18, bad("plan --workers 1", "@worker A\na 5 on=zz\n", "both --workers and @worker"), until=18)
T("on together with needs", 18, 18, bad("plan", "@worker A weld\n@worker B\na 5 on=B needs=weld\n", "no worker can do a"), ok("plan", "@worker B weld\n@worker A weld\na 5 on=A needs=weld\n", "0 5 a A"))
T("other commands check on, skills and pauses", 18, 2, *[bad(c, "a 5 on=2\n", "unknown worker 2") for c in ("summary", "critical", "why a", "why nope")],
  *[bad(c, "@pause 5\na 5\n", "line 1: no length") for c in ("summary", "critical", "why a")])
T("on with why and summary", 18, 18, ok("why b --workers 2", "a 10 on=1\nb 8 on=1\n", "start 10\nready 0\ndelay 10"),
  ok("summary --workers 2", "a 10 on=2\nb 8 on=2\n", "jobs 2\nend 18\nwork 18\nworker 1 busy 0 idle 18\nworker 2 busy 18 idle 0\nlate 0"))
T("on has no influence on critical", 18, 14, ok("critical --workers 2", "a 10 on=2\nb 5 a on=1\n", "a 10\nb 5\ntotal 15"))

# %% 19 fewer workers
FEWER = "@worker Anna\n@worker Bob\nbuild 30\nsweep 10\n"
T("fewer workers example", 19, 19, ok("plan --workers 1", FEWER, "0 30 build Anna\n30 40 sweep Anna"))
T("no numbered workers are added", 19, 19, ok("plan --workers 5", FEWER, "0 30 build Anna\n0 10 sweep Bob"),
  ok("summary --workers 5", FEWER, "jobs 2\nend 30\nwork 40\nworker Anna busy 30 idle 0\nworker Bob busy 10 idle 20\nlate 0"))
T("missing workers do not appear in summary", 19, 19, ok("summary --workers 1", FEWER, "jobs 2\nend 40\nwork 40\nworker Anna busy 40 idle 0\nlate 0"),
  ok("summary --workers 2", "a 5\n@worker C\n@worker B\n@worker A\n", "jobs 1\nend 5\nwork 5\nworker C busy 5 idle 0\nworker B busy 0 idle 5\nlate 0"))
T("jobs that need a missing worker", 19, 19, bad("plan --workers 1", "@worker Anna\n@worker Bob weld\na 5 on=Bob\n", "unknown worker Bob"),
  bad("plan --workers 1", "@worker Anna\n@worker Bob weld\na 5 needs=weld\n", "no worker can do a"), bad("critical --workers 1", "@worker Anna\n@worker Bob\na 5 on=bob\n", "unknown worker bob"),
  bad("why a --workers 1", "@worker Anna\n@worker Bob weld\na 5 needs=weld\n", "no worker can do a"))
T("lines of missing workers are checked", 19, 19, bad("plan --workers 1", "@worker A\n@worker b!b\n", "line 2: bad name b!b"), bad("plan --workers 1", "@worker A\n@worker B\n@worker b\n", "line 3: duplicate worker b"))
T("worker lines and workers option leave other faults", 19, 19, bad("plan --workers 1", "a 5 a\n@worker A\n", "cycle a a"))
T("why with fewer workers", 19, 19, ok("why sweep --workers 1", FEWER, "start 30\nready 0\ndelay 30"), ok("why sweep", FEWER, "start 0\nready 0\ndelay 0"))

# %% 20 chart
CHART = "build 30\nsweep 15\n@pause 30 5\npaint 20 build\n"
T("chart example", 20, 20, ok("chart --step 10 --workers 2", CHART, "from 0 to 55 step 10\n1 ######\n2 ##.=.."))
T("chart fills up names, default step", 20, 20, ok("chart", "@worker Al\n@worker Barbara\nbuild 30\nsweep 10\n", "from 0 to 30 step 15\nAl      ##\nBarbara #."),
  ok("chart --workers 10", "a 15\n", "from 0 to 15 step 15\n1  #\n" + "".join(f"{n}  .\n" for n in range(2, 10)) + "10 ."))
T("chart without jobs", 20, 20, ok("chart", "", "from 0 to 0 step 15"), ok("chart --step 7", "@worker Al\n@pause 0 5\n", "from 0 to 0 step 7"))
T("last step of the chart is cut off at the end", 20, 20, ok("chart --step 10 --workers 2", "a 55\nb 50\n@pause 55 10\n", "from 0 to 55 step 10\n1 ######\n2 #####."),
  ok("chart --step 60", "a 5\n", "from 0 to 5 step 60\n1 #"))
T("work goes before pause and pause before nothing", 20, 20, ok("chart --step 10", "a 15\nb 10 a\n@pause 15 15\n", "from 0 to 40 step 10\n1 ##=#"),
  ok("chart --step 10", "a 10 after=30\n@pause 5 1\n", "from 0 to 40 step 10\n1 =..#"))
T("step in hours", 20, 7, ok("chart --step 1h", "a 1h30m\n", "from 0 to 90 step 60\n1 ##"), ok("chart --step 0h30m", "a 1h\n", "from 0 to 60 step 30\n1 ##"),
  *[arg(f"chart --step {v}", "bad value for --step") for v in ("0h0m", "1h30", "1667h", "1H")])
T("step follows the rules of options", 20, 4, arg("chart --step", "missing value for --step"), arg("chart --step 5 --step 5", "repeated option --step"), arg("chart --step 0", "bad value for --step"),
  arg("chart --step 100000", "bad value for --step"), arg("chart --step --step", "bad value for --step"), arg("plan --step 0", "bad value for --step"))
T("every command accepts step", 20, 4, ok("plan --step 5", "a 10\n", "0 10 a"), ok("critical --step 5", "a 10\n", "a 10\ntotal 10"), ok("why --step 5 a", "a 10\n", "start 0\nready 0\ndelay 0"),
  ok("summary --step 5", "a 10\n", "jobs 1\nend 10\nwork 10\nworker 1 busy 10 idle 0\nlate 0"))
T("chart with a clock", 20, 10, ok("chart --clock 23:30", "a 40\n", "from 23:30 to 00:10+1 step 15\n1 ###"), ok("chart --clock 08:00", "", "from 08:00 to 08:00 step 15"))
T("chart with fewer workers", 20, 19, ok("chart --workers 1", "@worker Al\n@worker Barbara\na 15\n", "from 0 to 15 step 15\nAl #"), ok("chart --workers 9", "@worker Al\n@worker Bo\na 15\n", "from 0 to 15 step 15\nAl #\nBo ."))
T("chart follows long chains first", 20, 15, ok("chart --workers 2 --step 5", CHAINS, "from 0 to 45 step 5\n1 #######..\n2 #########"))
T("chart with on", 20, 18, ok("chart --step 5", ON, "from 0 to 10 step 5\nAnna #.\nBob  ##"), bad("chart", "a 5 on=2\n", "unknown worker 2"))
T("chart with skills", 20, 13, ok("chart --step 10", SKILLS, "from 0 to 30 step 10\nAnna #..\nBob  ###"), bad("chart", "f 5 needs=weld\n", "no worker can do f"))
T("chart with priorities", 20, 6, ok("chart --workers 2 --step 10", "a 10\nb 20 prio=9\n", "from 0 to 20 step 10\n1 ##\n2 #."))

# %% older rules on newer things
T("priority goes first after a pause", 16, 6, ok("plan", "@pause 0 10\na 30\nb 5 prio=6\n", "0 10 @pause\n10 15 b\n15 45 a"))
T("priority among jobs for the same worker", 18, 6, ok("plan", "@worker A\n@worker B\na 30 on=A\nb 5 on=A prio=6\nc 10 prio=0\n", "0 5 b A\n0 10 c B\n5 35 a A"))
T("pauses do not split the chain order", 16, 15, ok("plan", "s 10\na 5\nb 10 a\n@pause 15 5\n", "0 5 a\n5 15 s\n15 20 @pause\n20 30 b"))
T("job with a long chain still waits for its earliest start", 15, 9, ok("plan", "a 10 after=5\nb 50 a\nc 20\n", "0 20 c\n20 30 a\n30 80 b"))
T("earliest start of a job for one worker", 18, 9, ok("plan --workers 2", "a 10 on=2 after=5\nb 8 on=2\n", "0 8 b 2\n8 18 a 2"))
T("chart shows waiting for the earliest start", 20, 9, ok("chart --step 5", "a 5\nb 5 after=15\n", "from 0 to 20 step 5\n1 #..#"))
T("chart has worker lines in the order of the text", 20, 12, ok("chart --step 5", "a 10\n@worker Zoe\nb 5\n@worker Al\n", "from 0 to 10 step 5\nZoe ##\nAl  #."))
T("chart prints worker names as introduced", 20, 5, ok("chart --step 5", "@worker Al\n@worker bob\na 5 on=BOB # x\n", "from 0 to 5 step 5\nAl  .\nbob #"))
T("on ignores case and output keeps the introduced name", 18, 5, ok("plan", "@worker Anna\n@worker bOb\na 5 on=BoB\n", "0 5 a bOb"), bad("plan", "@worker Anna\na 5 on=BoB\n", "unknown worker BoB"))
T("summary counts late jobs of fewer workers", 19, 11, ok("summary --workers 1", "@worker A\n@worker B\na 10 due=10\nb 5 due=10\n", "jobs 2\nend 15\nwork 15\nworker A busy 15 idle 0\nlate 1"))
T("late job for one worker", 18, 11, ok("plan --workers 2", "a 10 on=2\nb 5 on=2 due=3\n", "0 10 a 2\n10 15 b 2 late 12"))
T("long chains first in summary of named workers with skills", 15, 8, ok("summary", "@worker A x\n@worker B\ns 20 needs=x\nb 10\np 15 b\n", "jobs 3\nend 30\nwork 45\nworker A busy 30 idle 0\nworker B busy 15 idle 15\nlate 0"))
T("skills with a pause", 16, 13, ok("plan", "@worker A\n@worker B weld\nf 10 needs=weld\ng 5 needs=weld\n@pause 10 5\n", "0 10 f B\n10 15 @pause\n15 20 g B"))
T("skills in why", 17, 13, ok("why g", "@worker A\n@worker B weld\nf 10 needs=weld\ng 5 needs=weld\n", "start 10\nready 0\ndelay 10"))
T("skills with fewer workers", 19, 13, ok("plan --workers 2", "@worker A\n@worker B weld\n@worker C weld\nf 10 needs=weld\ng 5 needs=weld\n", "0 10 f B\n10 15 g B"))
T("pause with fewer workers", 19, 16, ok("plan --workers 1", "@worker A\n@worker B\n@pause 10 5\na 10\nb 5\n", "0 10 a A\n10 15 @pause\n15 20 b A"))
T("critical is not changed by the order of turns", 15, 14, ok("critical", "b 10\na 10\nx 5 a\ny 5 b\n", "b 10\ny 5\ntotal 15"))
T("first faulty line counts for directives and jobs alike", 16, 2, bad("plan", "@pause 5 0\n@worker\na 0\n", "line 1: bad length 0"), bad("plan", "@worker A we!d\n@pause\n", "line 1: bad name we!d"),
  bad("plan", "a 5 zz\n@pause\n", "line 1: unknown job zz"))
T("shortest cycle among settings of every kind", 18, 3, bad("plan", "a 5 on=1 c after=5 b\nb 5 due=9 a\nc 5 a\n", "cycle a c a"))

# %% several small tests of one requirement become one


def merge(name, *parts):
    chosen = [next(t for t in tests if t["name"] == part) for part in parts]
    assert len({(t["since"], t.get("until"), t["rule"]) for t in chosen}) == 1, name
    first = chosen[0]
    for other in chosen[1:]:
        first["calls"] += other["calls"]
        first["expect"] += other["expect"]
        tests.remove(other)
    assert len(first["calls"]) <= 12, name
    first["name"] = name


merge("plan: later dependencies, empty text, spaces", "example: dependency on a later line", "texts without jobs print nothing", "spaces, leading zeros and repeated dependency", "longest length and no line end at the end")
merge("plan: turn of jobs with dependencies", "job that became possible goes before later one", "job waits for all of its dependencies")
merge("plan: text order among all jobs that can start", "free worker takes first job in the text", "text order before long chains count")
merge("first faulty line, leftmost word, blank lines counted", "blank lines are counted", "duplicate job stands left of its bad length", "missing length stands after the bad name", "first faulty line and leftmost word")
merge("unknown jobs, jobs of faulty lines count", "unknown job", "job with a faulty line still counts as a job")
merge("which cycle is printed", "cycle example and self dependency", "cycle starts at first job that depends on itself", "shortest cycle", "equally short cycles follow the order in the line")
merge("several workers and their numbers", "two workers", "one worker given shows the number", "workers without work")
merge("faults of options and values that look like options", "faults of options", "option value may look like an option")
merge("names ignore case, errors quote as written", "duplicate in other case is quoted as written", "cycle prints names as introduced", "unknown job is quoted as written")
merge("comments", "example with case and comments", "comment lines are counted, comments cut words")
merge("priority decides the turn", "priority example", "default priority is 5", "setting before and between dependencies", "priority only counts among jobs that can start")
merge("bad and repeated priorities", "bad priorities", "repeated priority, bad value wins")
merge("lengths in hours and minutes", "hours example", "all forms of a length")
merge("summary before due times", "summary example", "summary without workers and without jobs")
merge("earliest start", "earliest start example", "start exactly at the earliest start", "worker does not hold back")
merge("times of day", "clock example", "clock over several days", "clock leaves words in errors alone")
merge("late jobs in plan", "due example", "due has no influence on the plan")
merge("who can do a job", "skills example", "job waits for the skilled worker", "all skills are needed", "numbered workers have no skills", "order of faults with skills")
merge("critical chain and equal chains", "critical example", "equal chains follow the text", "greatest sum of the whole chain", "settings and workers have no influence on critical")
merge("remaining chain decides after priority", "long chain example", "equal remaining chains follow the text", "priority goes before the chain", "settings have no influence on the chain")
merge("remaining chain is the greatest branch over all following jobs", "chain is the greatest branch, not all following jobs", "chain goes on through several jobs")
merge("chains with several workers", "chains with two workers", "chains with named workers")
merge("jobs around pauses", "pause example", "job that runs into a pause is passed over", "job may end when a pause starts", "pause with two workers and in summary")
merge("which pauses are printed", "overlapping pauses", "pause not before the end of the last job is not printed")
merge("why explains the start", "why example", "why without dependencies", "why lists dependencies as written in the line")
merge("faults of the job name for why", "missing and second name", "unknown job for why comes after faults in the text")
merge("jobs for one worker", "on example", "on with numbered workers", "on with why and summary")
merge("unknown workers and jobs with both on and needs", "unknown workers", "order of faults with on", "on together with needs")
merge("only the first workers are there", "fewer workers example", "no numbered workers are added", "missing workers do not appear in summary", "why with fewer workers")
merge("faults with missing workers", "jobs that need a missing worker", "lines of missing workers are checked", "worker lines and workers option leave other faults")
merge("chart: names, steps and an empty text", "chart example", "chart fills up names, default step", "chart without jobs")
merge("chart: signs and the last step", "last step of the chart is cut off at the end", "work goes before pause and pause before nothing")

with open("tests.jsonl", "w", encoding="utf-8") as file:
    file.writelines(json.dumps(row) + "\n" for row in tests)
