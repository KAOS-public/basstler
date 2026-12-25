"""Reading the jobs, named workers and pauses from their text form."""

import re
from dataclasses import dataclass

from cycles import shortest_circle
from names import name_key
from times import parse_time

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,19}")
LONGEST = 99999  # minutes
LATEST_POINT = 99999  # the latest point in time that a setting may give
PRIORITY = re.compile(r"[0-9]")


class JobError(Exception):
    """The text does not describe a set of jobs that can be done."""


@dataclass(frozen=True)
class Job:
    name: str
    length: int
    # Each once, in the order of the line, spelled as the job's own line does.
    dependencies: tuple
    priority: int = 5  # the higher, the sooner it has its turn
    after: int | None = None  # the minute before which it must not start
    due: int | None = None  # the minute by which it should have ended
    needs: frozenset = frozenset()  # the keys of the skills it takes
    on: str | None = None  # the only worker who may do it, as written

    @property
    def earliest_start(self):
        """Return the minute from which on the job may start."""
        return self.after or 0

    @property
    def demands(self):
        """Return what decides who can do the job.

        The same workers can do all jobs with equal demands.
        """
        only = None if self.on is None else name_key(self.on)
        return self.needs, only


@dataclass(frozen=True)
class Worker:
    name: str
    skills: frozenset = frozenset()  # the keys of the skills

    def can_do(self, job):
        needs, only = job.demands
        return needs <= self.skills and only in (None, name_key(self.name))


@dataclass(frozen=True)
class Pause:
    """A time during which no worker works."""

    start: int
    length: int

    @property
    def end(self):
        return self.start + self.length


@dataclass(frozen=True)
class Text:
    """What the text says, each in the order of its lines."""

    jobs: list
    workers: list  # the named Workers who are there; empty if none is named
    pauses: list  # the Pauses


def first_named(named_workers, workers_option):
    """Return the named workers who are there.

    These are the first as many as workers_option, the value of --workers,
    says, or all of them if it is None.
    """
    return named_workers[:workers_option]


def workers_for(named_workers, workers_option):
    """Return the workers in their order.

    These are the named ones, or numbered ones if there are none;
    workers_option is the value of --workers, or None.
    """
    count = workers_option or 1
    return named_workers or [Worker(str(n)) for n in range(1, count + 1)]


def parse_priority(word):
    """Return the priority, or None if the word is not one."""
    return int(word) if PRIORITY.fullmatch(word) else None


def parse_point(word):
    """Return the point in time, or None if the word is not an allowed one."""
    time = parse_time(word)
    if time is None or time > LATEST_POINT:
        return None
    return time


def parse_worker_name(word):
    """Return the word, or None if it is not formed like a name."""
    return word if NAME.fullmatch(word) else None


def parse_needs(word):
    """Return the keys of the skills, or None if the word is not a list."""
    skills = word.split(",")
    if not all(NAME.fullmatch(skill) for skill in skills):
        return None
    return skill_keys(skills)


def skill_keys(skills):
    """Return what skills are matched by; naming one twice changes nothing."""
    return frozenset(name_key(skill) for skill in skills)


# Each setting's key names its field of Job, which has the default, and the
# parser of its value, which returns None for a bad value.
SETTINGS = {
    "prio": ("priority", parse_priority),
    "after": ("after", parse_point),
    "due": ("due", parse_point),
    "needs": ("needs", parse_needs),
    "on": ("on", parse_worker_name),
}


def parse_text(text, workers_option):
    """Return the Text; workers_option is the value of --workers, or None.

    All checks of the text are made here, so that every command makes them.
    Faults of single lines are raised before faults that belong to no line.
    """
    lines = [without_comment(line) for line in re.split("\r?\n", text)]
    names = names_of_jobs(lines)
    jobs, workers = {}, {}  # both map the key of a name to what it names
    pauses = []
    for number, line in enumerate(lines, start=1):
        if not line:
            continue
        try:
            read_line(line, jobs, workers, pauses, names)
        except JobError as fault:
            raise JobError(f"line {number}: {fault}") from None
    named = first_named(list(workers.values()), workers_option)
    present = workers_for(named, workers_option)
    check_workers_exist(jobs.values(), present)
    check_able_workers(jobs.values(), present)
    check_circles(jobs)
    return Text(list(jobs.values()), named, pauses)


def read_line(line, jobs, workers, pauses, all_names):
    """Add what the line holds to what the earlier lines hold."""
    if is_directive(line):
        read_directive(line, workers, pauses)
    else:
        job = parse_line(line, jobs.keys(), all_names)
        jobs[name_key(job.name)] = job


def is_directive(line):
    """Tell whether the line, without spaces around it, is not a job."""
    return line.startswith("@")


def without_comment(line):
    """Return the line without its comment and the spaces around the rest."""
    return line.partition("#")[0].strip(" ")


def names_of_jobs(lines):
    """Map the key of each job's name to its spelling, faulty lines too."""
    names = (
        line.split(" ")[0]
        for line in lines
        if line and not is_directive(line)
    )
    return {name_key(name): name for name in names}


def read_directive(line, workers, pauses):
    """Add the worker or the pause of the line to those of earlier lines."""
    directive, *words = re.split(" +", line)
    if directive == "@worker":
        worker = parse_worker(words, workers.keys())
        workers[name_key(worker.name)] = worker
    elif directive == "@pause":
        pauses.append(parse_pause(words))
    else:
        raise JobError(f"unknown directive {directive}")


def parse_worker(words, earlier_keys):
    """Return the worker of the words after @worker, or raise a fault."""
    if not words:
        raise JobError("no name")
    name, *skills = words
    check_name(name)
    if name_key(name) in earlier_keys:
        raise JobError(f"duplicate worker {name}")
    for skill in skills:
        check_name(skill)
    return Worker(name, skill_keys(skills))


def parse_pause(words):
    """Return the pause of the words after @pause, or raise a fault.

    The words are checked from left to right, a missing word last.
    """
    if not words:
        raise JobError("no time")
    time_word, *rest = words
    start = parse_point(time_word)
    if start is None:
        raise JobError(f"bad time {time_word}")
    if not rest:
        raise JobError("no length")
    length_word, *extra = rest
    length = parse_length(length_word)
    if extra:
        raise JobError(f"unexpected word {extra[0]}")
    return Pause(start, length)


def parse_line(line, earlier_keys, all_names):
    """Return the job of the line, or raise its leftmost fault.

    The words are checked from left to right, a missing word last.
    """
    name, *words = re.split(" +", line)
    check_name(name)
    if name_key(name) in earlier_keys:
        raise JobError(f"duplicate job {name}")
    if not words:
        raise JobError("no length")
    length_word, *rest = words
    length = parse_length(length_word)
    dependencies, settings = parse_after_length(rest, all_names)
    return Job(name, length, dependencies, **settings)


def parse_after_length(words, all_names):
    """Return the dependencies and the settings, which may stand mixed.

    The settings are given as a map from fields of Job to their values.
    """
    dependencies = []
    settings = {}
    for word in words:
        if "=" in word:
            add_setting(word, settings)
        else:
            dependencies.append(find_dependency(word, all_names))
    return tuple(dict.fromkeys(dependencies)), settings


def add_setting(word, settings):
    """Add the value of the setting to those of its line read before."""
    key, _, value_word = word.partition("=")
    if key not in SETTINGS:
        raise JobError(f"unknown setting {word}")
    field, parse = SETTINGS[key]
    value = parse(value_word)
    # A bad value goes before a repetition, as every "bad" fault does.
    if value is None:
        raise JobError(f"bad setting {word}")
    if field in settings:
        raise JobError(f"repeated setting {word}")
    settings[field] = value


def check_name(word):
    if not NAME.fullmatch(word):
        raise JobError(f"bad name {word}")


def find_dependency(word, all_names):
    """Return the name of the job meant, as that job's line spells it."""
    check_name(word)
    if name_key(word) not in all_names:
        raise JobError(f"unknown job {word}")
    return all_names[name_key(word)]


def parse_length(word):
    """Return the length in minutes."""
    length = parse_time(word)
    if length is None or not 1 <= length <= LONGEST:
        raise JobError(f"bad length {word}")
    return length


def check_workers_exist(jobs, workers):
    """Require that every worker a job is meant for is one of the workers."""
    keys = {name_key(worker.name) for worker in workers}
    for job in jobs:
        if job.on is not None and name_key(job.on) not in keys:
            raise JobError(f"unknown worker {job.on}")


def check_able_workers(jobs, workers):
    """Require that for every job there is a worker who can do it."""
    for job in jobs:
        if not any(worker.can_do(job) for worker in workers):
            raise JobError(f"no worker can do {job.name}")


def check_circles(jobs):
    """Require that no job depends on itself, directly or through others."""
    graph = {job.name: job.dependencies for job in jobs.values()}
    circle = shortest_circle(graph)
    if circle:
        raise JobError(f"cycle {' '.join(circle)}")
