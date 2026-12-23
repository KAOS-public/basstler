"""A scheduler: reads jobs from standard input and prints a plan for workers."""

import os
import re
import sys
from dataclasses import dataclass, field

LATEST_STEP = 20
MINUTES_PER_DAY = 1440
LONGEST = 99999

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,19}")
PLAIN_MINUTES = re.compile(r"[0-9]{1,5}")
HOURS_AND_MINUTES = re.compile(r"(?:([0-9]{1,5})h)?(?:([0-9]{1,5})m)?")
CLOCK = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")

COMMANDS = {"plan": 1, "summary": 8, "critical": 14, "why": 17, "chart": 20}
"""Every command with the requirement that introduced it."""
OPTIONS = {"--workers": 4, "--clock": 10, "--step": 20}
"""Every option with the requirement that introduced it."""
SETTINGS = {"prio": 6, "after": 9, "due": 11, "needs": 13, "on": 18}
"""Every job setting with the requirement that introduced it."""
DIRECTIVES = {"@worker": 12, "@pause": 16}
"""Every directive with the requirement that introduced it."""


class Fault(Exception):
    """A fault to report: its text after ``error: `` and the exit code."""

    def __init__(self, message, code=1):
        super().__init__(message)
        self.message = message
        self.code = code


# %% reading words


def is_name(word):
    """Whether the word is formed like a name."""
    return NAME.fullmatch(word) is not None


def same(name):
    """The form in which names are compared."""
    return name if step() < 5 else name.lower()


def step():
    """The requirement after which the program behaves."""
    return int(os.environ.get("REFERENCE_STEP", LATEST_STEP))


def read_minutes(word, lowest):
    """The minutes a length or point in time stands for, None if not allowed."""
    if PLAIN_MINUTES.fullmatch(word):
        minutes = int(word)
    else:
        match = HOURS_AND_MINUTES.fullmatch(word)
        if step() < 7 or not word or not match:
            return None
        hours, rest = match.groups()
        if hours is not None and rest is not None and int(rest) > 59:
            return None
        minutes = int(hours or 0) * 60 + int(rest or 0)
    return minutes if lowest <= minutes <= LONGEST else None


# %% arguments


@dataclass
class Arguments:
    """What the command line asks for."""

    command: str
    workers: int | None = None
    clock: int | None = None
    step: int = 15
    job: str | None = None


def read_option(option, value):
    """The value of an option, None if it is not allowed."""
    if option == "--workers":
        if re.fullmatch(r"[0-9]{1,2}", value) and int(value) > 0:
            return int(value)
        return None
    if option == "--clock":
        match = CLOCK.fullmatch(value)
        return int(match[1]) * 60 + int(match[2]) if match else None
    return read_minutes(value, 1)


def read_arguments(words):
    """Read the command line, reporting its leftmost fault."""
    if not words:
        raise Fault("no command", 2)
    if COMMANDS.get(words[0], LATEST_STEP + 1) > step():
        raise Fault(f"unknown command {words[0]}", 2)
    arguments = Arguments(words[0])
    seen = set()
    position = 1
    while position < len(words):
        word = words[position]
        position += 1
        if word.startswith("--") and step() >= 4:
            if OPTIONS.get(word, LATEST_STEP + 1) > step():
                raise Fault(f"unknown option {word}", 2)
            if word in seen:
                raise Fault(f"repeated option {word}", 2)
            if position == len(words):
                raise Fault(f"missing value for {word}", 2)
            value = read_option(word, words[position])
            if value is None:
                raise Fault(f"bad value for {word}", 2)
            seen.add(word)
            setattr(arguments, word[2:], value)
            position += 1
        elif arguments.command == "why" and arguments.job is None:
            arguments.job = word
        else:
            raise Fault(f"unexpected argument {word}", 2)
    if arguments.command == "why" and arguments.job is None:
        raise Fault("no job given", 2)
    return arguments


# %% the text


@dataclass
class Job:
    """One job as its line describes it."""

    name: str
    length: int
    position: int
    dependencies: list = field(default_factory=list)
    settings: dict = field(default_factory=dict)
    chain: int = 0
    """Its length plus the longest chain that follows it."""

    @property
    def priority(self):
        """How urgent the job is, 9 most."""
        return self.settings.get("prio", 5)

    @property
    def after(self):
        """The minute before which it must not start."""
        return self.settings.get("after", 0)


@dataclass
class Worker:
    """Someone who does jobs."""

    name: str
    skills: set = field(default_factory=set)

    def can_do(self, job):
        """Whether the job's settings allow this worker."""
        wanted = job.settings.get("on")
        if wanted is not None and same(wanted) != same(self.name):
            return False
        return job.settings.get("needs", set()) <= self.skills


@dataclass
class Pause:
    """A time in which nobody works."""

    start: int
    end: int


def read_setting(key, value):
    """The value of a job setting, None if it is not allowed."""
    if key == "prio":
        return int(value) if re.fullmatch(r"[0-9]", value) else None
    if key == "needs":
        skills = value.split(",")
        return {same(skill) for skill in skills} if all(map(is_name, skills)) else None
    if key == "on":
        return value if is_name(value) else None
    return read_minutes(value, 0)


class Text:
    """The jobs, workers and pauses of the input."""

    def __init__(self, source):
        self.jobs = {}
        self.workers = {}
        self.pauses = []
        lines = [self.words_of(line) for line in source.split("\n")]
        self.known = {
            same(words[0]) for words in lines if words and not self.is_directive(words)
        }
        for number, words in enumerate(lines, 1):
            if not words:
                continue
            fault = (
                self.read_directive(words)
                if self.is_directive(words)
                else self.read_job(words)
            )
            if fault:
                raise Fault(f"line {number}: {fault}")

    @staticmethod
    def words_of(line):
        """The words of a line without its comment."""
        if step() >= 5:
            line = line.split("#")[0]
        return [word for word in line.split(" ") if word]

    @staticmethod
    def is_directive(words):
        """Whether the line is no job."""
        return step() >= 12 and words[0].startswith("@")

    def read_directive(self, words):
        """Take in a line starting with ``@``; return its fault, if any."""
        if DIRECTIVES.get(words[0], LATEST_STEP + 1) > step():
            return f"unknown directive {words[0]}"
        if words[0] == "@worker":
            return self.read_worker(words)
        return self.read_pause(words)

    def read_worker(self, words):
        """Take in a worker; return the line's fault, if any."""
        if len(words) < 2:
            return "no name"
        name, skills = words[1], words[2:]
        if not is_name(name):
            return f"bad name {name}"
        if same(name) in self.workers:
            return f"duplicate worker {name}"
        if skills and step() < 13:
            return f"unexpected word {skills[0]}"
        for skill in skills:
            if not is_name(skill):
                return f"bad name {skill}"
        self.workers[same(name)] = Worker(name, {same(skill) for skill in skills})
        return None

    def read_pause(self, words):
        """Take in a pause; return the line's fault, if any."""
        if len(words) < 2:
            return "no time"
        start = read_minutes(words[1], 0)
        if start is None:
            return f"bad time {words[1]}"
        if len(words) < 3:
            return "no length"
        length = read_minutes(words[2], 1)
        if length is None:
            return f"bad length {words[2]}"
        if len(words) > 3:
            return f"unexpected word {words[3]}"
        self.pauses.append(Pause(start, start + length))
        return None

    def read_job(self, words):
        """Take in a job; return the line's fault, if any."""
        name = words[0]
        if not is_name(name):
            return f"bad name {name}"
        if same(name) in self.jobs:
            return f"duplicate job {name}"
        if len(words) < 2:
            return "no length"
        length = read_minutes(words[1], 1)
        if length is None:
            return f"bad length {words[1]}"
        job = Job(name, length, len(self.jobs))
        for word in words[2:]:
            if "=" in word and step() >= 6:
                fault = self.add_setting(job, word)
            else:
                fault = self.add_dependency(job, word)
            if fault:
                return fault
        self.jobs[same(name)] = job
        return None

    @staticmethod
    def add_setting(job, word):
        """Give the job a setting; return the word's fault, if any."""
        key, value = word.split("=", 1)
        if SETTINGS.get(key, LATEST_STEP + 1) > step():
            return f"unknown setting {word}"
        setting = read_setting(key, value)
        if setting is None:
            return f"bad setting {word}"
        if key in job.settings:
            return f"repeated setting {word}"
        job.settings[key] = setting
        return None

    def add_dependency(self, job, word):
        """Give the job a dependency; return the word's fault, if any."""
        if not is_name(word):
            return f"bad name {word}"
        if same(word) not in self.known:
            return f"unknown job {word}"
        if same(word) not in job.dependencies:
            job.dependencies.append(same(word))
        return None


# %% dependencies as a whole


def distances_to(target, jobs):
    """How many dependencies lead from each job to the target, at least one."""
    dependents = dependents_of(jobs)
    distances = {}
    front = [target]
    distance = 0
    while front:
        distance += 1
        reached = []
        for key in front:
            for dependent in dependents[key]:
                if dependent not in distances:
                    distances[dependent] = distance
                    reached.append(dependent)
        front = reached
    return distances


def dependents_of(jobs):
    """For each job the jobs depending directly on it, in the text's order."""
    dependents = {key: [] for key in jobs}
    for key, job in jobs.items():
        for dependency in job.dependencies:
            dependents[dependency].append(key)
    return dependents


def dependency_order(jobs):
    """The jobs with every dependency before its dependents; cyclic ones left out."""
    dependents = dependents_of(jobs)
    missing = {key: len(job.dependencies) for key, job in jobs.items()}
    order = [key for key in jobs if missing[key] == 0]
    for key in order:
        for dependent in dependents[key]:
            missing[dependent] -= 1
            if missing[dependent] == 0:
                order.append(dependent)
    return order


def check_cycles(jobs):
    """Report the first job that waits for itself."""
    if len(dependency_order(jobs)) == len(jobs):
        return
    for first in jobs:
        distances = distances_to(first, jobs)
        if first not in distances:
            continue
        names = [jobs[first].name]
        key = first
        for remaining in range(distances[first] - 1, 0, -1):
            key = next(
                dependency
                for dependency in jobs[key].dependencies
                if dependency != first and distances.get(dependency) == remaining
            )
            names.append(jobs[key].name)
        names.append(jobs[first].name)
        raise Fault("cycle " + " ".join(names))


def measure_chains(jobs):
    """Set the remaining chain of every job."""
    dependents = dependents_of(jobs)
    for key in reversed(dependency_order(jobs)):
        following = max((jobs[other].chain for other in dependents[key]), default=0)
        jobs[key].chain = jobs[key].length + following


# %% the plan


@dataclass
class Assignment:
    """A job with its worker and start."""

    job: Job
    worker: int
    start: int

    @property
    def end(self):
        """The minute the job is finished."""
        return self.start + self.job.length

    @property
    def late(self):
        """By how many minutes the due time is missed."""
        return max(0, self.end - self.job.settings.get("due", self.end))


class Plan:
    """Who does which job when."""

    def __init__(self, jobs, workers, pauses):
        self.jobs = jobs
        self.workers = workers
        self.pauses = pauses
        self.assignments = {}
        self.fill()

    @property
    def end(self):
        """The minute the last job ends."""
        return max((done.end for done in self.assignments.values()), default=0)

    @staticmethod
    def turn(job):
        """The sort key deciding which job has its turn first."""
        chain = job.chain if step() >= 15 else 0
        return (-job.priority, -chain, job.position)

    def fill(self):
        """Give every job a worker and a start."""
        waiting = sorted(self.jobs, key=lambda key: self.turn(self.jobs[key]))
        free_from = [0] * len(self.workers)
        moments = {0}
        moments.update(job.after for job in self.jobs.values())
        moments.update(pause.end for pause in self.pauses)
        while waiting:
            now = min(moments)
            moments.remove(now)
            for key in list(waiting):
                job = self.jobs[key]
                if not self.can_start(job, now):
                    continue
                worker = next(
                    (
                        index
                        for index, worker in enumerate(self.workers)
                        if free_from[index] <= now and worker.can_do(job)
                    ),
                    None,
                )
                if worker is None:
                    continue
                self.assignments[key] = Assignment(job, worker, now)
                free_from[worker] = now + job.length
                moments.add(now + job.length)
                waiting.remove(key)

    def can_start(self, job, now):
        """Whether dependencies, earliest start and pauses allow it now."""
        if job.after > now:
            return False
        for dependency in job.dependencies:
            done = self.assignments.get(dependency)
            if done is None or done.end > now:
                return False
        return not self.is_paused(now, now + job.length)

    def is_paused(self, start, end):
        """Whether some part of the time is in a pause."""
        return any(pause.start < end and start < pause.end for pause in self.pauses)

    def of_worker(self, index):
        """The assignments of one worker."""
        return [done for done in self.assignments.values() if done.worker == index]


def choose_workers(text, count):
    """The workers who are there."""
    if not text.workers:
        return [Worker(str(number)) for number in range(1, (count or 1) + 1)]
    if count is not None and step() < 19:
        raise Fault("both --workers and @worker")
    return list(text.workers.values())[:count]


def check_workers(jobs, workers):
    """Report a job that asks for an unknown worker or that nobody can do."""
    names = {same(worker.name) for worker in workers}
    for job in jobs.values():
        wanted = job.settings.get("on")
        if wanted is not None and same(wanted) not in names:
            raise Fault(f"unknown worker {wanted}")
    for job in jobs.values():
        if not any(worker.can_do(job) for worker in workers):
            raise Fault(f"no worker can do {job.name}")


# %% output


class Report:
    """The answers of all commands."""

    def __init__(self, text, plan, arguments):
        self.text = text
        self.plan = plan
        self.arguments = arguments

    def point(self, minute):
        """A point in time as it is printed."""
        if self.arguments.clock is None:
            return str(minute)
        days, rest = divmod(self.arguments.clock + minute, MINUTES_PER_DAY)
        shown = f"{rest // 60:02}:{rest % 60:02}"
        return f"{shown}+{days}" if days else shown

    def plan_lines(self):
        """The lines of ``plan``."""
        shows_worker = self.arguments.workers is not None or self.text.workers
        entries = []
        for done in self.plan.assignments.values():
            line = f"{self.point(done.start)} {self.point(done.end)} {done.job.name}"
            if shows_worker:
                line += f" {self.plan.workers[done.worker].name}"
            if done.late:
                line += f" late {done.late}"
            entries.append((done.start, done.worker, line))
        for index, pause in enumerate(self.plan.pauses):
            if pause.start < self.plan.end:
                line = f"{self.point(pause.start)} {self.point(pause.end)} @pause"
                entries.append((pause.start, index, line))
        return [line for _, _, line in sorted(entries, key=lambda entry: entry[:2])]

    def summary_lines(self):
        """The lines of ``summary``."""
        end = self.plan.end
        lines = [
            f"jobs {len(self.plan.jobs)}",
            f"end {self.point(end)}",
            f"work {sum(job.length for job in self.plan.jobs.values())}",
        ]
        for index, worker in enumerate(self.plan.workers):
            busy = sum(done.job.length for done in self.plan.of_worker(index))
            lines.append(f"worker {worker.name} busy {busy} idle {end - busy}")
        if step() >= 11:
            late = sum(done.late > 0 for done in self.plan.assignments.values())
            lines.append(f"late {late}")
        return lines

    def critical_lines(self):
        """The lines of ``critical``."""
        jobs = self.plan.jobs
        dependents = dependents_of(jobs)
        candidates = list(jobs)
        lines = []
        total = 0
        while candidates:
            key = max(candidates, key=lambda candidate: jobs[candidate].chain)
            lines.append(f"{jobs[key].name} {jobs[key].length}")
            total += jobs[key].length
            candidates = dependents[key]
        return [*lines, f"total {total}"]

    def why_lines(self):
        """The lines of ``why``."""
        done = self.plan.assignments.get(same(self.arguments.job))
        if done is None:
            raise Fault(f"unknown job {self.arguments.job}", 2)
        lines = [f"start {self.point(done.start)}"]
        ready = done.job.after
        for key in done.job.dependencies:
            dependency = self.plan.assignments[key]
            ready = max(ready, dependency.end)
            lines.append(f"{dependency.job.name} ends {self.point(dependency.end)}")
        if "after" in done.job.settings:
            lines.append(f"after {self.point(done.job.after)}")
        return [*lines, f"ready {self.point(ready)}", f"delay {done.start - ready}"]

    def chart_lines(self):
        """The lines of ``chart``."""
        end, size = self.plan.end, self.arguments.step
        lines = [f"from {self.point(0)} to {self.point(end)} step {size}"]
        if not self.plan.jobs:
            return lines
        width = max(len(worker.name) for worker in self.plan.workers)
        for index, worker in enumerate(self.plan.workers):
            bar = [
                "=" if self.plan.is_paused(start, min(start + size, end)) else "."
                for start in range(0, end, size)
            ]
            for done in self.plan.of_worker(index):
                for slot in range(done.start // size, (done.end - 1) // size + 1):
                    bar[slot] = "#"
            lines.append(f"{worker.name:<{width}} {''.join(bar)}")
        return lines


def answer(words, source):
    """The lines the program prints for its arguments and input."""
    arguments = read_arguments(words)
    text = Text(source)
    workers = choose_workers(text, arguments.workers)
    check_workers(text.jobs, workers)
    check_cycles(text.jobs)
    measure_chains(text.jobs)
    report = Report(text, Plan(text.jobs, workers, text.pauses), arguments)
    commands = {
        "plan": report.plan_lines,
        "summary": report.summary_lines,
        "critical": report.critical_lines,
        "why": report.why_lines,
        "chart": report.chart_lines,
    }
    return commands[arguments.command]()


def main():
    """Answer one call."""
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        lines, code = answer(sys.argv[1:], sys.stdin.read()), 0
    except Fault as fault:
        lines, code = [f"error: {fault.message}"], fault.code
    for line in lines:
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
