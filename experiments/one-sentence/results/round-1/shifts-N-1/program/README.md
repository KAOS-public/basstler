# Job planner

`python3 main.py plan` reads jobs from standard input and prints when each is done.
`python3 main.py summary` prints only the totals of that plan.
`python3 main.py critical` prints the chain of jobs that limits how fast all
can be done (see 14).
`python3 main.py why <job>` explains when a job starts in the plan (see 17).
`python3 main.py chart` draws the plan, with `--step <length>` minutes per
character (see 20).
With `--workers <n>`, or with `@worker <name>` lines in the text, several workers
share the jobs; with both, only the first `n` named workers are there (see 19).
Named workers can have skills that jobs take (see 13).
A job can be reserved for one worker (see 18).
With `@pause <start> <length>` lines, no job runs at those times (see 16).
With `--clock <hh:mm>`, points in time are shown as time of day.
Python 3 standard library only. Run the tests with `python3 -m pytest`.

## Requirements in force

Every new requirement leaves these standing unless it changes them; keep this
list up to date.

### 1. A plan for one worker (the default, see 4)

Input:

- Each line that is not a directive (see 12) is one job: its name, its length in minutes, then the names of the
  jobs it depends on and its settings (see 6), separated by one or more spaces,
  never tabs.
- Blank lines and spaces around a line are ignored. Comments are too (see 5).
- A name has 1 to 20 characters: letters `a-z`, `A-Z`, digits, `-`, `_`; the
  first is a letter or digit.
- A length is 1 to 99999 minutes, written in one of the forms of 7.
- A dependency may stand on a later line; naming it twice changes nothing.

Planning: one worker does one job at a time, without interruption, from minute 0
on. Whenever free, the worker takes, among the jobs that can start (their
dependencies are all finished, and see 9), the one whose turn it is (see 15).
Who can do a job: see 13 and 18.

Output: a line per job, `<start> <end> <name>`, by start. Exit code 0. An empty
text prints nothing.

Example: `paint 20 build` / `build 30` gives `0 30 build` / `30 50 paint`.

### 2. Faults

Every command, now or later, checks the whole text the same way before printing.
Every fault prints exactly one line, starting `error: `, and nothing else. Words
are quoted as written (for names in a cycle, see 5).

Faults in the arguments give exit code 2 and go before faults in the text, which
give exit code 1. The leftmost faulty argument is reported.

- `error: no command`
- `error: unknown command <word>`: the first argument
- `error: unexpected argument <word>`: one too many
- `error: no job given` and `error: unknown job <word>`: see 17

A fault in a line prints `error: line <n>: <fault>`. Lines, blank ones too, count
from 1.

- `bad name <word>`, for dependencies too
- `duplicate job <word>`: an earlier line has this name
- `no length`: the line ends after the name
- `bad length <word>`

The first faulty line is reported, and in it the leftmost faulty word; a missing
word stands after all others. If a word has several faults, the one starting with
`bad` is reported. Faults belonging to no line are reported only if no line is
faulty.

Choices made where the requirement is silent:

- The fault line goes to standard error; standard output stays empty.
- A line holding only whitespace, tabs included, is blank.
- A line break inside an argument is shown as `\n` or `\r`, to keep one line.
- Text is read as UTF-8; other bytes are quoted back unchanged.

### 3. Impossible dependencies

A dependency that is not the name of a job anywhere in the text is a fault of
its line: `unknown job <word>`. A job whose own line has a fault still counts as
a job here.

Jobs that wait for each other in a circle are a fault that belongs to no line:
`error: cycle <name> <name> ...`. The first name is the job standing first in
the text among all jobs that depend on themselves, directly or through others.
Each next name is a dependency of the one before, and the last name is the first
one again. The shortest such circle through the first job is printed. If several
are equally short, then at the first place where they differ the dependency
written further left in the line of the job before is taken.

Example: `a 5 b` / `b 5 c a` / `c 5 a` prints `error: cycle a b a`. A job that
depends on itself prints, for example, `error: cycle a a`.

Choice made where the requirement is silent: the name of a job is the first word
of a line that is not blank, whatever else is wrong with that line.

### 4. Several workers, and options

`--workers <n>`, 1 to 99 in one or two digits (`01` is 1), sets the number of
workers, numbered from 1. Without it there is one. (With `@worker` lines, see 19.) At every minute, jobs ending
then are finished first. Then, while a worker is free and a job can start, the
job whose turn it is (see 15) goes to the lowest-numbered free worker (but see
13).

If the option is given, even with 1, plan lines end with the worker's number:
`0 30 build 1`. Jobs starting together are printed in worker order.

Every option, now or later, stands anywhere after the command, and the argument
right after it is its value, whatever that looks like. Every command accepts
every option, even where it changes nothing. Any other argument starting with
`--` is an option. Faults, which are faults in the arguments (see 2):

- `error: unknown option <word>`
- `error: repeated option <word>`: at the second one
- `error: missing value for <option>`
- `error: bad value for <option>`

The first two are faults of the option's argument, the last two of the value's.

Choice made where the requirement is silent: the first argument is always the
command, so an option before it gives `unknown command`.

### 5. Upper and lower case, and comments

Names of every kind, now or later (not commands, options or directives), are
compared without regard to upper and lower case, wherever they are given: in the
text or in the arguments. So `Build` and `build` on two job lines are a duplicate
job.

Output prints a name as it is spelled where the thing itself is introduced; for
a job that is the first word of its own line. This includes the names in a cycle.
Only an error that quotes a faulty word shows that word as it was written in that
place.

A `#` anywhere in a line starts a comment: it and the rest of the line are
ignored, even directly after a word. A line with only a comment is a blank line
and is still counted.

Example: `Build 30   # the shell` / `paint 20 BUILD#walls` gives `0 30 Build` /
`30 50 paint`.

### 6. Settings of a job, and priority

After the length, a job line can hold settings, words of the form
`<key>=<value>`, before, between or after the dependencies. Every word containing
`=` in that part of the line is a setting. The key is what stands before the
first `=`.

The first setting is `prio=<n>`, one digit from 0 to 9; a job without it has 5.
Among the jobs that can start, the one with the highest priority has its turn
first; among equal ones, see 15.

For every setting, now or later: keys are lower case only, and each may stand
once per line. These faults of the line quote the whole word:

- `unknown setting <word>`
- `repeated setting <word>`: at the second one
- `bad setting <word>`: the value is not allowed

So a second `prio` with a bad value is a `bad setting` (see 2).

Example: `sweep 10` / `build 30 prio=8` gives `0 30 build` / `30 40 sweep`.

### 7. Hours and minutes

Wherever the program reads a length or a point in time, now or later, in the text
or as the value of an option, all these forms are allowed (the one exception is
`--clock`, see 10):

- `450`: minutes
- `450m`: minutes
- `7h`: hours
- `7h30m`: hours and minutes; here the minutes are at most 59

Each number has one to five digits, and the letters are lower case. Nothing else
may stand in the word, so `7h30`, `1.5h` and `30m7h` are faults. The limits of
the place where the word stands apply to the total in minutes: a job of
`1666h39m` is allowed, one of `1667h` or `0h0m` is a `bad length`.

These forms do not change the output: it shows whole minutes (but see 10).

Example: `build 1h30m` / `paint 45m build` gives `0 90 build` / `90 135 paint`.

### 8. A summary

The command `summary` works out the same plan as `plan` but prints only totals:

- `jobs <n>`: how many jobs there are
- `end <n>`: the point in time when the last job ends
- `work <n>`: the lengths of all jobs added up
- `worker <number> busy <n> idle <n>`: one line per worker, in their order, also
  for those who get no job. `busy` is the sum of the lengths of the worker's
  jobs, `idle` is the time from minute 0 to the end of the last job, less `busy`.
- `late <n>`: the number of late jobs (see 11), also if it is 0; always the
  very last line.

The worker lines are printed even without `--workers`; then there is only
worker 1. For a text without jobs, the end is minute 0 and all other numbers
are 0. All numbers of minutes are whole minutes (see 7; for `end` see 10).

Example: `summary --workers 2` with `build 40` / `sweep 20` / `paint 20 build`
prints `jobs 3`, `end 60`, `work 80`, `worker 1 busy 60 idle 0` and
`worker 2 busy 20 idle 40` and `late 0`, each on its own line.

### 9. Earliest start

The setting `after=<time>` (see 6) gives the point in time, 0 to 99999 minutes,
written in one of the forms of 7, before which the job must not start. It may
start exactly then. Without it the job may start at once.

Until that time the job is treated like one whose dependencies are not finished:
others go first, whatever their priority. If no job can start, the worker waits
until one can. A worker never holds back for a job that will become possible
later. This holds for every worker (see 4).

Example: `paint 20 after=1h prio=9` / `build 50` / `sweep 30` / `clean 5 paint`
gives `0 50 build` / `50 80 sweep` / `80 100 paint` / `100 105 clean`. Without
the line for `sweep`, `paint` would start at 60.

### 10. Time of day

`--clock <hh:mm>`, an option (see 4), says what time of day minute 0 is. The
value has exactly two digits, a colon and two digits, from `00:00` to `23:59`;
no other form is allowed here, and anything else is a `bad value for --clock`.

With it, every point in time that any command prints, now or later, is shown as
time of day in the form `hh:mm`. If it falls on a later day than minute 0, `+`
and the number of days follow directly: `00:00+1` is the first midnight after
the start, `09:15+2` is two dates later. Without the option, points in time stay
minutes.

Lengths of time are never changed by it: work, busy, idle and the like stay
plain minutes. Words quoted in an error stay as written. It does not change how
the text is read (see 7 and 9).

Example: `plan --clock 22:30` with `build 1h` / `paint 45 build` gives
`22:30 23:30 build` / `23:30 00:15+1 paint`.

### 11. Due times

The setting `due=<time>` (see 6) gives the point in time, 0 to 99999 minutes,
written in one of the forms of 7, by which a job should have ended. It has no
influence on the plan. A job is late if it ends after its due time; ending
exactly then is not late. A job without the setting is never late.

In `plan`, the line of a late job gets ` late <minutes>` added at its very end,
after the worker if one is shown. The minutes are how long after its due time
the job ends; they are a length of time, so `--clock` does not change them (see
10). `summary` counts the late jobs (see 8). Late jobs leave the exit code 0.

Example: `plan --workers 1` with `build 50 due=50` / `paint 20 build due=1h`
gives `0 50 build 1` / `50 70 paint 1 late 10`.

### 12. Workers with names

A line whose first word starts with `@` is not a job but a directive.
`@worker <name>` introduces a worker, with a name formed like a job's (see 1,
and 5 for case). Such lines may stand anywhere and give the workers' order. A
worker and a job may share a name.

If there is at least one such line, these are the workers, in place of numbered
ones (see 4; `--workers` can leave some of them out, see 19). The free worker standing first gets the job (but see 13). Every plan line shows
the worker's name where the number would be, also with only one worker; so does
`summary`: `worker Anna busy 60 idle 0`.

Faults of such a line:

- `unknown directive <word>`: the first word is not exactly `@worker` or
  `@pause` (see 16)
- `no name`: nothing follows
- `bad name <word>`
- `duplicate worker <word>`: an earlier line has this name

### 13. Skills

Words after the name in a `@worker` line are the worker's skills, each formed
like a job's name (see 1, and 5 for case); any other word there is a
`bad name <word>`.

The setting `needs=<skill>` or `needs=<skill>,<skill>,...` (see 6) says which
skills a job takes. Naming a skill twice changes nothing in either place. Only a
worker who has all of them can do it. Numbered workers have no skills.

A job whose turn it is goes to the first free worker who can do it. If no free
worker can, the job waits and the next one in turn is looked at.

If none of the workers, free or not, can do a job, that is a fault of the text
that belongs to no line: `error: no worker can do <name>`, with the first such
job in the text. It is reported before a cycle.

Example: `@worker Anna` / `@worker Bob weld` / `frame 30 needs=weld` /
`sweep 10` gives `0 10 sweep Anna` / `0 30 frame Bob`.

### 14. The critical chain

The command `critical` shows which jobs decide how fast everything can be done,
however many workers there are.

A chain is a row of jobs in which each one is a direct dependency of the next.
The command prints the chain with the greatest sum of lengths, from first to
last job, one line `<name> <length>` each, then a line `total <sum>`. Only
lengths and dependencies count; settings and workers have no influence. Lengths
and the sum are whole minutes, also with `--clock` (see 7 and 10).

If several chains have the same greatest sum, the one whose first job stands
earliest in the text is taken; if that is the same, the one whose second job
stands earliest, and so on.

Example: `paint 20 build` / `build 30` / `wire 20 build` / `test 5 wire` prints
`build 30`, `wire 20`, `test 5` and `total 55`, each on its own line. For a text
without jobs only `total 0` is printed.

### 15. Long chains first

Among the jobs that can start, the one with the highest priority (see 6) has its
turn first. Among jobs of equal priority, the one with the greatest remaining
chain goes first: its own length plus the greatest sum of lengths of any chain
(see 14) of jobs that follows it, each depending directly on the one before.
Settings of the jobs have no influence on this number. If the remaining chains
are equal too, the job standing first in the text goes first.

Example: `sweep 25` / `build 10` / `paint 20 build` gives `0 10 build` /
`10 35 sweep` / `35 55 paint`: the remaining chains are 30 for `build`, 25 for
`sweep` and 20 for `paint`.

### 16. Pauses

`@pause <start> <length>` is a line (see 12) that sets a pause for all workers:
a point in time, 0 to 99999, and a length, 1 to 99999, each in the forms of 7.
There may be several, even overlapping.

No job runs during any part of a pause, and jobs are not split. A job that would
run into a pause if started now is passed over for the next one in turn (see
15). A job may end exactly when a pause starts and start exactly when it ends.
In `summary`, pauses count as idle time; its end stays that of the last job.

`plan` also prints each pause that starts before the last job ends, as
`<start> <end> @pause`, sorted by start among the jobs; pauses with equal start
keep the text's order. `--clock` applies to both points (see 10).

Faults of the line: `no time`, `bad time <word>`, `no length`,
`bad length <word>`, `unexpected word <word>`. If both words are missing, it is
`no time`.

Example: `build 30` / `paint 20 build` / `@pause 40 10` gives `0 30 build` /
`40 50 @pause` / `50 70 paint`.

### 17. Why does a job start then?

The command `why` takes one more argument, a job's name (see 5 for case), and
explains when that job starts in the plan that `plan` works out:

- `start <point>`: when it starts
- `<name> ends <point>`: one line for each direct dependency, in the order
  written in the job's line, each only once, at its first place
- `after <point>`: the job's `after` time (see 9); left out without that setting
- `ready <point>`: the latest point in the lines between `start` and this one, or
  minute 0 without any
- `delay <minutes>`: how long after `ready` the job starts

`--clock` applies to all points, not to the delay (see 10).

The name may stand before, between or after the options. If it is missing, the
fault is `error: no job given`; it stands after all other arguments and missing
values. A second name is an `unexpected argument`. If the text has no job of
that name, `error: unknown job <word>` is printed with exit code 2. As this
needs the text, it alone is reported after all faults in the text.

Example: `why paint --workers 2` with `build 30` / `wire 50` /
`paint 20 build wire after=1h` / `@pause 70 10` prints `start 80`,
`build ends 30`, `wire ends 50`, `after 60`, `ready 60` and `delay 20`, each on
its own line.

### 18. Jobs for one worker

The setting `on=<worker>` (see 6) says that only this worker may do the job. The
value is formed like a job's name (see 1; else it is a `bad setting`) and
compared without regard to case (see 5). Numbered workers (see 4) are named by
their number without leading zeros, so `on=2` works with `--workers 3`, and
`on=1` always works if there are no `@worker` lines.

If there is no such worker, that is a fault of the text that belongs to no line:
`error: unknown worker <word>`, where the word is the value as written, for the
first such job in the text. It is reported before `no worker can do`. So every command, `critical` too, checks `on`
against the workers that `--workers` or the text give.

A job with both `on` and `needs` can only be done by that worker, and only if
they have the skills; if not, no worker can do it (see 13). A job whose worker
is busy waits, and the next one in turn is looked at.

Example: `@worker Anna` / `@worker Bob` / `sweep 10 on=bob` / `build 5` gives
`0 5 build Anna` / `0 10 sweep Bob`.

### 19. Fewer of the named workers

With `@worker` lines, `--workers <n>` (see 4) means that only the first `n`
workers introduced in the text are there. If the text introduces `n` or fewer,
all of them are there; no numbered ones are added. The lines of the others are
still checked for faults (see 12 and 13), but otherwise the plan is made as if
those lines did not exist: these workers appear in no output, and a job that
asks for one of them by name (see 18) asks for an unknown worker.

Example: `plan --workers 1` with `@worker Anna` / `@worker Bob` / `build 30` /
`sweep 10` gives `0 30 build Anna` / `30 40 sweep Anna`.

### 20. A chart

The command `chart` draws the plan that `plan` works out. Its first line is
`from <start> to <end> step <minutes>`: minute 0, the point in time when the last
job ends (`--clock` applies to both, see 10), and the minutes per character.
These are 15, unless the option `--step <length>` (see 4) sets them: 1 to 99999,
in one of the forms of 7.

Then follows one line per worker, in their order, also for those who get no job:
the name (the number for numbered workers), filled up with spaces to the length
of the longest worker name, one space, and one character for each step from
minute 0 on, until the end of the last job is covered. The last step is cut off
at that end.

- `#`: the worker is on a job during some part of the step
- `=`: otherwise, if some part of the step is in a pause
- `.`: otherwise

For a text without jobs, only the first line is printed.

Example: `chart --step 10 --workers 2` with `build 30` / `sweep 15` /
`@pause 30 5` / `paint 20 build` prints `from 0 to 55 step 10`, `1 ######` and
`2 ##.=..`, each on its own line.

## Code

- `main.py`: command line; `COMMANDS` maps each command to its function, which
  gets the already checked text and the options and returns the text to print.
- `options.py`: the arguments after the command; `OPTIONS` maps each option to
  its field in `Options` and the function reading its value.
- `settings.py`: the settings of a job; `SETTINGS` maps each key to its field in
  `Job` and the function reading its value.
- `times.py`: `read_minutes`, the one reader of lengths and points in time;
  `read_length` and `read_point`, which apply their limits; `read_time_of_day`
  for `--clock`; `format_point`, the one way to print a point in time.
- `faults.py`: the exceptions for faults and their exit codes.
- `jobs.py`: the `Job` and `Text` types and parsing and checking of the input
  text. `Job` holds names as introduced, so the other modules compare them
  exactly.
- `directives.py`: the lines starting with `@`.
- `pauses.py`: the `Pause` type.
- `workers.py`: the `Worker` type, which jobs a worker can do, sets of skills
  and numbered workers.
- `names.py`: how names are formed (`check_name`) and compared (`name_key`).
- `cycles.py`: finding the circle of dependencies to report.
- `plan.py`: scheduling and the output format of `plan`.
- `summary.py`: the totals printed by `summary`.
- `why.py`: finding the job asked about and the output of `why`.
- `chart.py`: the output of `chart`.
- `chain.py`: `longest_chains`, used for the turn order in `plan.py`, and
  finding and the output format of the chain printed by `critical`.
