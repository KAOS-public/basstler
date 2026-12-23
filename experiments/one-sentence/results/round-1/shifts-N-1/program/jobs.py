"""Jobs, workers, pauses and the text format they are read from."""

from dataclasses import dataclass

from cycles import find_cycle
from directives import add_directive, is_directive
from faults import Fault
from names import check_name, name_key
from pauses import Pause
from settings import add_setting, is_setting
from times import read_length
from workers import Worker, numbered_workers


@dataclass(frozen=True)
class Job:
    name: str  # as spelled on its own line
    minutes: int
    needs: tuple[str, ...]  # names of jobs, each once, in the order of the line
    priority: int = 5  # the higher, the sooner its turn
    after: int | None = None  # the `after` setting, None without it
    due: int | None = None  # the minute by which it should have ended
    skills: frozenset[str] = frozenset()  # what a worker must have to do it
    only_worker: str | None = None  # the `on` setting as written, None without it

    @property
    def earliest_start(self):
        """The minute before which the job must not start."""
        return self.after or 0


def read_need(word, spellings):
    """The name of the job meant by `word`, as spelled on the job's line."""
    check_name(word)
    key = name_key(word)
    if key not in spellings:
        raise Fault(f"unknown job {word}")
    return spellings[key]


def read_needs_and_settings(words, spellings):
    """What follows the length: dependencies and settings, mixed in any order.

    Returns the names depended on and the settings, by their field in `Job`.
    """
    needed = []
    settings = {}
    for word in words:
        if is_setting(word):
            add_setting(word, settings)
        else:
            needed.append(read_need(word, spellings))
    return tuple(dict.fromkeys(needed)), settings


def parse_job(words, earlier_keys, spellings):
    """Read one job: name, length, then dependencies and settings.

    The words are checked from left to right, so the leftmost fault is raised.
    """
    name, *rest = words
    check_name(name)
    if name_key(name) in earlier_keys:
        raise Fault(f"duplicate job {name}")
    if not rest:
        raise Fault("no length")
    length, *others = rest
    minutes = read_length(length)
    if minutes is None:
        raise Fault(f"bad length {length}")
    needs, settings = read_needs_and_settings(others, spellings)
    return Job(name, minutes, needs, **settings)


@dataclass(frozen=True)
class Text:
    """What the input text holds."""

    jobs: list[Job]  # in the order of the text
    workers: tuple[Worker, ...]  # from `@worker` lines, in their order
    pauses: tuple[Pause, ...]  # from `@pause` lines, in their order

    def crew(self, workers_option=None):
        """The workers who are there, in their order.

        `workers_option` is the value of `--workers`, None if it is not given.
        With `@worker` lines, only that many of the first of them are there, all
        without the option. Otherwise the workers are numbered ones.
        """
        if self.workers:
            return self.workers[:workers_option]
        return numbered_workers(workers_option or 1)


def strip_comment(line):
    """The line without its comment, which a `#` anywhere starts."""
    return line.partition("#")[0]


def split_words(line):
    """The words of a line. Only spaces separate them."""
    return [word for word in line.split(" ") if word]


def content_lines(text):
    """The number and words of each line that is not blank, without comments."""
    lines = map(strip_comment, text.split("\n"))
    return [
        (number, split_words(line))
        for number, line in enumerate(lines, start=1)
        if line.strip()
    ]


def job_spellings(lines):
    """From the key of each job name to its spelling where it is introduced."""
    spellings = {}
    # Every line but a directive names a job, even a faulty one.
    for _, words in lines:
        if not is_directive(words):
            spellings.setdefault(name_key(words[0]), words[0])
    return spellings


def parse_lines(lines):
    """What the lines hold. Raises a Fault for the first faulty line."""
    spellings = job_spellings(lines)
    jobs = []
    job_keys = set()
    workers = {}  # from the key of each name to its `Worker`
    pauses = []
    for number, words in lines:
        try:
            if is_directive(words):
                add_directive(words, workers, pauses)
            else:
                jobs.append(parse_job(words, job_keys, spellings))
                job_keys.add(name_key(jobs[-1].name))
        except Fault as fault:
            raise Fault(f"line {number}: {fault}") from None
    return Text(jobs, tuple(workers.values()), tuple(pauses))


def check_cycles(jobs):
    cycle = find_cycle({job.name: job.needs for job in jobs})
    if cycle:
        raise Fault(f"cycle {' '.join(cycle)}")


def check_worker_names(jobs, workers):
    """Each job's `on` setting must name one of the workers."""
    keys = {name_key(worker.name) for worker in workers}
    for job in jobs:
        if job.only_worker is not None and name_key(job.only_worker) not in keys:
            raise Fault(f"unknown worker {job.only_worker}")


def check_able_workers(jobs, workers):
    """Each job must have a worker who can do it, free or not."""
    for job in jobs:
        if not any(worker.can_do(job) for worker in workers):
            raise Fault(f"no worker can do {job.name}")


def parse_text(text, workers_option=None):
    """Read all jobs, workers and pauses. Blank lines are skipped.

    `workers_option` is the value of `--workers`, None if it is not given.
    Raises a Fault for the first faulty line or, if no line is faulty, for an
    unknown worker, or else for a job that no worker can do, or else for jobs
    that wait for each other in a circle.
    """
    parsed = parse_lines(content_lines(text))
    workers = parsed.crew(workers_option)
    check_worker_names(parsed.jobs, workers)
    check_able_workers(parsed.jobs, workers)
    check_cycles(parsed.jobs)
    return parsed


def parse_jobs(text):
    """The jobs of the text, checked as by `parse_text`."""
    return parse_text(text).jobs
