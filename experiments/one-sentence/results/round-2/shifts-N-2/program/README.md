# Job planner

Reads jobs from standard input and prints when each is done, the totals, the
critical chain, why a job starts when it does, or a chart of the plan.

    python3 main.py plan [--workers <n>] [--clock <hh:mm>] < jobs.txt
    python3 main.py summary [--workers <n>] [--clock <hh:mm>] < jobs.txt
    python3 main.py critical [--workers <n>] [--clock <hh:mm>] < jobs.txt
    python3 main.py why <job> [--workers <n>] [--clock <hh:mm>] < jobs.txt
    python3 main.py chart [--step <length>] [--workers <n>] [--clock <hh:mm>] < jobs.txt
    python3 -m pytest

## Requirements in force

Each new requirement comes to someone who has not seen the earlier ones, so
keep this section up to date.

### Arguments

- The first argument is the command.
- Every option, now or later, stands anywhere after the command, and the
  argument right after it is its value, whatever that looks like.
- Every command, now or later, accepts every option, even where it changes
  nothing.
- Any other argument after the command that starts with `--` is an option.
- `why` takes one more argument, a job's name, which may stand before, between
  or after the options. No other command takes one. A second one is an
  `unexpected argument`.
- `--workers <n>`: the number of workers, 1 to 99, written with one or two
  digits (`01` is 1). Without it there is one worker, unless the text names
  its workers; with such names it says how many of them are there (see
  "Workers with names").
- `--clock <hh:mm>`: the time of day of minute 0, exactly two digits, a colon
  and two digits, from `00:00` to `23:59`; no other form is allowed here. See
  "Printed points in time".
- `--step <length>`: the minutes per character of `chart`, 1 to 99999, in any
  form under "Lengths and points in time"; without it 15.

### Input

- Each line that is not blank and whose first word does not start with `@`
  is one job: its name, its length, then the names of the
  jobs it depends on, separated by one or more spaces, never tabs.
- After the length, the line can also hold settings, before, between or after
  the dependencies. Every word containing `=` in that part of the line is a
  setting, `<key>=<value>`; the key is what stands before the first `=`. A word
  with `=` as the name or length is an ordinary faulty name or length.
- For every setting, now or later: keys are lower case only, and each may stand
  once per line.
- `prio=<n>`: the job's priority, one digit from 0 to 9; without it 5.
- `after=<time>`: the job's earliest start, a point in time from 0 to 99999
  minutes; without it 0.
- `needs=<skill>` or `needs=<skill>,<skill>,...`: the skills the job takes,
  each formed like a job's name; without it none. Naming one twice changes
  nothing. See "Skills".
- `due=<time>`: the point in time, from 0 to 99999 minutes, by which the job
  should have ended; without it the job has none. It has no influence on the
  plan. A job is late if it ends after its due time; ending exactly then is not
  late.
- `on=<worker>`: only this worker may do the job; the value is formed like a
  job's name. See "Jobs for one worker".
- A `#` anywhere in a line starts a comment: it and the rest of the line are
  ignored, even directly after a word. A line with only a comment is a blank
  line.
- Blank lines and spaces around a line are ignored.
- A name has 1 to 20 characters: `a-z`, `A-Z`, digits, `-`, `_`; the first is a
  letter or digit.
- A length is 1 to 99999 minutes, written in one of the forms under
  "Lengths and points in time".
- A dependency may stand on a later line; naming it twice changes nothing.

### Workers with names

- A line whose first word starts with `@` is not a job. `@worker <name>`
  introduces a worker, with a name formed like a job's. Such lines may stand
  anywhere and give the workers' order.
- Words after the worker's name are the worker's skills, each formed like a
  job's name. Naming one twice changes nothing.
- A worker and a job may share a name.
- If there is at least one such line, these are the workers, in place of
  numbered ones, however many there are.
- With such lines, `--workers <n>` means that only the first `n` workers
  introduced in the text are there. If the text introduces `n` or fewer, all of
  them are there; no numbered ones are added.
- The lines of the others are still checked for faults, but otherwise the plan
  is made as if they did not exist: these workers appear in no output, and a job
  that asks for one of them by name (`on`) asks for an unknown worker.
- Every plan line, and every worker line of `summary`, shows the worker's name
  where the number would be: `worker Anna busy 60 idle 0`.

For example, the text

    @worker Anna
    build 30
    paint 20
    @worker bo

gives

    0 30 build Anna
    0 20 paint bo

With `--workers 1`, the text

    @worker Anna
    @worker Bob
    build 30
    sweep 10

gives

    0 30 build Anna
    30 40 sweep Anna

### Pauses

- `@pause <start> <length>` sets a pause for all workers. `<start>` is a point
  in time from 0 to 99999 minutes, `<length>` 1 to 99999 minutes. There may be
  any number of such lines, anywhere; pauses may overlap.
- No job runs during any part of a pause, and jobs are not split. A job that
  would run into a pause if started now is passed over for the next one in
  turn. A job may end exactly when a pause starts and start exactly when it
  ends.
- Pauses have no influence on `critical` or on remaining chains.

For example, the text

    build 30
    paint 20 build
    @pause 40 10

gives

    0 30 build
    40 50 @pause
    50 70 paint

### Skills

- Only a worker who has all the skills a job needs can do it, and for a job with
  `on` only the worker named there (see "Jobs for one worker"). Numbered workers
  have no skills.
- A job whose turn it is goes to the first free worker who can do it. If no
  free worker can, the job waits and the next one in turn is looked at.
- Every job needs some worker, free or not, who can do it (see "Faults").

For example, the text

    @worker Anna
    @worker Bob weld
    frame 30 needs=weld
    sweep 10

gives

    0 10 sweep Anna
    0 30 frame Bob

### Jobs for one worker

- A job with `on=<worker>` can only be done by that worker. If it also has
  `needs`, the worker must have the skills too.
- The value is a worker's name. Numbered workers are named by their number
  without leading zeros: `on=2` works with `--workers 3`, `on=02` is an unknown
  worker, and `on=1` always works if there are no `@worker` lines.

For example, the text

    @worker Anna
    @worker Bob
    sweep 10 on=bob
    build 5

gives

    0 5 build Anna
    0 10 sweep Bob

### Lengths and points in time

- Wherever a length or a point in time is read, now or later, in the text or as
  the value of an option, all these forms are allowed (the one exception is
  the value of `--clock`):
  - `450`: minutes
  - `450m`: minutes
  - `7h`: hours
  - `7h30m`: hours and minutes; here the minutes are at most 59
- Each number has one to five digits, and the letters are lower case. Nothing
  else may stand in the word, so `7h30`, `1.5h` and `30m7h` are faults.
- The limits of the place where the word stands apply to the total in minutes:
  a job of `1666h39m` is allowed, one of `1667h` or `0h0m` is a `bad length`.
- Output shows whole minutes.

For example, the text

    build 1h30m
    paint 45m build

gives

    0 90 build
    90 135 paint

### Printed points in time

- Without `--clock`, points in time are printed in minutes.
- With `--clock`, every point in time that any command prints, now or later, is
  shown as time of day, `hh:mm`. If it falls on a later day than minute 0, `+`
  and the number of days follow directly: `00:00+1` is the first midnight after
  the start, `09:15+2` is two dates later.
- Lengths of time are never changed by it: work, busy, idle and the like stay
  plain minutes, as are the minutes a job is late. Words quoted in an error
  stay as written.

For example, with `--clock 22:30` the text

    build 1h
    paint 45 build

gives

    22:30 23:30 build
    23:30 00:15+1 paint

### Names

- Names of every kind, now or later, are compared without regard to upper and
  lower case, wherever they are given: in the text or in the arguments. So
  `Build` and `build` are the same job. Commands, options, directives and
  setting keys are not names.
- Output prints a name as it is spelled where the thing itself is introduced;
  for a job that is the first word of its own line. This includes the names in
  a cycle. Only an error that quotes a faulty word shows that word as it was
  written in that place.

### Faults

- Every command, now or later, checks the whole text the same way before
  printing.
- Every fault prints exactly one line, starting `error: `, and nothing else.
  Words are quoted as written in the faulty place.
- Faults in the arguments give exit code 2 and go before faults in the text,
  which give exit code 1. The leftmost faulty argument is reported:
  - `error: no command`
  - `error: unknown command <word>`: the first argument
  - `error: unexpected argument <word>`: one too many
  - `error: unknown option <word>`
  - `error: repeated option <word>`: at the second one
  - `error: missing value for <option>`
  - `error: bad value for <option>`
  - `error: no job given`: `why` without a job's name; it stands after all
    other arguments and missing values
- `error: unknown job <word>`, with exit code 2: the text has no job of the name
  given to `why`. As this needs the text, it alone is reported after all faults
  in the text.
- `unknown option` and `repeated option` are faults of the option's argument,
  `missing value` and `bad value` faults of the value's.
- A fault in a line prints `error: line <n>: <fault>`. Lines, blank ones too,
  count from 1. The faults are:
  - `bad name <word>`, for dependencies, workers and their skills too: any
    word after `@worker` that is not formed like a name
  - `duplicate job <word>`: an earlier line has this name
  - `no length`: the line ends after the name
  - `bad length <word>`
  - `unknown job <word>`: a dependency that is not the name of a job anywhere
    in the text; a job whose own line is faulty still counts as a job
  - `unknown setting <word>`: no setting has this key
  - `repeated setting <word>`: at the second one with this key
  - `bad setting <word>`: the value is not allowed
  - `unknown directive <word>`: a first word starting with `@` that is not
    exactly `@worker` or `@pause`
  - `no name`: nothing follows `@worker`
  - `duplicate worker <word>`: an earlier line has this worker's name
  - `no time`: nothing follows `@pause`
  - `bad time <word>`: the start of a pause is not allowed
  - `no length` and `bad length <word>`, for pauses too
  - `unexpected word <word>`: a word after the length of a pause
- The setting faults quote the whole word.
- The first faulty line is reported, and in it the leftmost faulty word; a
  missing word stands after all others. If a word has several faults, the one
  starting with `bad` is reported.
- Faults belonging to no line are reported only if no line is faulty.
- There are three such faults; if several apply, the first here is reported:
  - `error: unknown worker <word>`: a job's `on` names no worker; the value is
    quoted as written, for the first such job in the text
  - `error: no worker can do <name>`: none of the workers, free or not, can do
    the job; the first such job in the text is named
  - jobs that wait for each other in a circle:
    `error: cycle <name> <name> ...`. The first name is the job standing first in
    the text among all that depend on themselves, directly or through others.
    Each next name is a dependency of the one before, and the last is the first
    again. The shortest such circle through the first job is printed; of equally
    short ones, where they first differ, the one taking the dependency written
    further left in the line of the job before. A job depending on itself gives,
    for example, `error: cycle a a`.

For example, this text gives `error: cycle a b a`:

    a 5 b
    b 5 c a
    c 5 a

### `plan`

- Workers are numbered from 1, unless the text names them. Each does one job at a time, without
  interruption, from minute 0 on.
- A job can start once all its dependencies are finished and its `after` time
  has come; it may start exactly then. Until both hold, others go first,
  whatever their priority.
- A job also waits while it would run into a pause (see "Pauses").
- A job also waits while no free worker can do it (see "Skills" and "Jobs for
  one worker").
- If no job can start that a free worker can do, the worker waits. A worker never holds
  back for a job that will become possible later.
- At every minute, jobs ending then are finished first. Then the jobs that can
  start have their turns, the one with the highest priority first, of equal
  ones the one with the greatest remaining chain, and if those are equal too,
  the one standing first in the text. Each goes to the free worker who can
  do it and stands first: that with the lowest number, or the first named.
- The remaining chain of a job is its own length plus the greatest sum of
  lengths of any chain of jobs that follows it, where each following job
  depends directly on the one before. Only lengths and dependencies count:
  settings (of the job and of those following), workers and options have no
  influence on it.
- Prints a line per job, `<start> <end> <name>`, by start; jobs starting
  together are printed in worker order. Exit code 0.
- Each pause that starts before the last job ends is printed too, as
  `<start> <end> @pause`, sorted by start among the jobs; pauses with equal
  start keep the text's order. Each has its own line, even if pauses overlap.
- If `--workers` is given, even with 1, or the text names its workers, each
  line ends with the worker's number or name: `<start> <end> <name> <worker>`.
- The line of a late job gets ` late <minutes>` added at its very end, after the
  worker if one is shown. The minutes are how long after its due time the job
  ends. Exit code 0 even so.
- An empty text prints nothing.

For example, the text

    paint 20 build
    build 30

gives

    0 30 build
    30 50 paint

and with `--workers 2`

    0 30 build 1
    30 50 paint 1

The text

    Build 30   # the shell
    paint 20 BUILD#walls

gives

    0 30 Build
    30 50 paint

The text

    sweep 10
    build 30 prio=8

gives

    0 30 build
    30 40 sweep

The text

    sweep 25
    build 10
    paint 20 build

gives, as the remaining chains are 30 for `build`, 25 for `sweep` and 20 for
`paint`,

    0 10 build
    10 35 sweep
    35 55 paint

The text

    paint 20 after=1h prio=9
    build 50
    sweep 30
    clean 5 paint

gives

    0 50 build
    50 80 sweep
    80 100 paint
    100 105 clean

With `--workers 1`, the text

    build 50 due=50
    paint 20 build due=1h

gives

    0 50 build 1
    50 70 paint 1 late 10

### `summary`

- Works out the same plan as `plan`, but prints only totals. Exit code 0.
- The lines, in this order:
  - `jobs <n>`: how many jobs there are
  - `end <t>`: the point in time when the last job ends
  - `work <n>`: the lengths of all jobs added up
  - `worker <w> busy <b> idle <i>`: one line per worker, in their order, also
    for those who get no job. `<b>` is the sum of the lengths of the worker's
    jobs, `<i>` the time from minute 0 to the end of the last job, less `<b>`.
  Pauses count as idle time.
  - `late <n>`: the number of late jobs, always printed, also as `late 0`;
    it stays the very last line
- The worker lines are printed even without `--workers`; then, if the text
  names no workers, there is only worker 1.
- For a text without jobs, the end is minute 0 and all other numbers are 0
  (`jobs`, `work`, `busy`, `idle`, `late`); the worker lines are still printed.

For example, with `--workers 2` the text

    build 40
    sweep 20
    paint 20 build

gives

    jobs 3
    end 60
    work 80
    worker 1 busy 60 idle 0
    worker 2 busy 20 idle 40
    late 0

### `critical`

- Shows which jobs decide how fast everything can be done, however many workers
  there are. Exit code 0.
- A chain is a row of jobs in which each one is a direct dependency of the next.
  Prints the chain with the greatest sum of lengths, from first to last job, one
  line `<name> <length>` each, then `total <sum>`. Lengths and the sum are plain
  minutes.
- Only lengths and dependencies count; settings, workers and options have no
  influence. The text and the arguments are still checked as for every command.
- If several chains have the same greatest sum, the one whose first job stands
  earliest in the text is printed; if that is the same, the one whose second job
  stands earliest, and so on.
- For a text without jobs it prints only `total 0`.

For example, the text

    paint 20 build
    build 30
    wire 20 build
    test 5 wire

gives

    build 30
    wire 20
    test 5
    total 55

### `why`

- `why <job>` explains when that job starts in the plan of `plan`. Exit code 0.
- The lines, in this order:
  - `start <t>`: when it starts
  - `<name> ends <t>`: one line for each direct dependency, in the order written
    in the job's line, each only once, at its first place
  - `after <t>`: the job's `after` time; left out without that setting (`after=0`
    is a setting and is printed)
  - `ready <t>`: the latest time in the lines between `start` and `ready`, or
    minute 0 without any
  - `delay <n>`: how many minutes after `ready` the job starts
- `delay` is a length; all other times are points in time.

For example, `why paint` with the text

    build 30
    wire 20 after=30 prio=6
    sweep 30
    paint 5 build wire after=1h

gives

    start 80
    build ends 30
    wire ends 50
    after 60
    ready 60
    delay 20

### `chart`

- Draws the plan of `plan`. Exit code 0.
- The first line is `from <start> to <end> step <minutes>`: minute 0, the point
  in time when the last job ends, and the minutes per character (`--step`).
  `<start>` and `<end>` are points in time; `<minutes>` is a length, printed as
  whole minutes.
- Then one line per worker, in their order, also for those who get no job: the
  name (the number, if the text names no workers), filled up with spaces to the
  length of the longest worker name, one space, and one character for each step
  from minute 0 on, until the end of the last job is covered. The last step is
  cut off at that end.
  - `#`: the worker is on a job during some part of the step
  - `=`: otherwise, if some part of the step is in a pause
  - `.`: otherwise
- For a text without jobs, only the first line is printed.

For example, `chart --step 10 --workers 2` with the text

    build 30
    sweep 15
    @pause 30 5
    paint 20 build

gives

    from 0 to 55 step 10
    1 ######
    2 ##.=..

## Choices not set by any requirement

A requirement may change these freely.

- A line may end in `\r\n` as well as `\n`. A lone `\r` is part of its word.
- Fault lines go to standard error.
- Bytes that are not UTF-8 make their word faulty and are quoted unchanged.
- A newline inside a quoted argument is printed as `\n`, so that the fault stays
  on one line.

## Layout

- `main.py`: commands and output; new commands go in `COMMANDS`, which also says
  whether one takes a job's name.
- `arguments.py`: reading the command line; new options go in `OPTIONS` and
  `Options`.
- `jobs.py`: reading and checking the text, jobs, workers and pauses; new settings go in `SETTINGS` and
  `Job`.
- `times.py`: reading lengths and points in time; use `parse_time` for all of
  them, except the value of `--clock`. Print every point in time with
  `show_point`.
- `names.py`: comparing names; use `name_key` wherever names are matched.
- `cycles.py`: finding the circle of dependencies to report.
- `pauses.py`: the time that pauses leave for jobs.
- `chart.py`: drawing the rows of `chart`.
- `plan.py`: scheduling, also which worker gets which job.
- `critical.py`: finding the chain of dependencies with the greatest length, and
  each job's remaining chain.
