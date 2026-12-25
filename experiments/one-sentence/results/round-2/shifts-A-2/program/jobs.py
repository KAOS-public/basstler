"""Jobs, and the text that they, the named workers and the pauses are in."""

import re
from dataclasses import dataclass

from cycles import find_cycle
from durations import parse_length, parse_point_in_time
from names import TextFault, check_name, is_name, name_key
from pauses import Pause, parse_pause
from workers import Demand, Worker, make_team, parse_worker

PRIORITY = re.compile(r"[0-9]")


@dataclass(frozen=True)
class Job:
    name: str
    length: int
    # The names as their own lines spell them, each once.
    dependencies: tuple[str, ...]
    # The higher, the sooner the job has its turn.
    priority: int = 5
    # The job must not start before this minute; None: no such setting.
    after: int | None = None
    # The job is late if it ends after this minute; None: it never is.
    due: int | None = None
    # The keys of the skills that a worker must all have to do the job.
    needs: frozenset[str] = frozenset()
    # The only worker who may do the job, as written; None: any may.
    on: str | None = None

    @property
    def demand(self):
        """Return what the job asks of its worker."""
        on_key = None if self.on is None else name_key(self.on)
        return Demand(self.needs, on_key)


def resolve_dependency(word, spellings):
    """Return the name of the job meant, as its own line spells it."""
    check_name(word)
    if name_key(word) not in spellings:
        raise TextFault(f"unknown job {word}")
    return spellings[name_key(word)]


def parse_priority(word):
    """Return the digit that the word is, or None."""
    return int(word) if PRIORITY.fullmatch(word) else None


def parse_skills(word):
    """Return the keys of the skills listed between commas, or None."""
    skills = word.split(",")
    if not all(map(is_name, skills)):
        return None
    return frozenset(map(name_key, skills))


def parse_worker_name(word):
    """Return the word if it is formed like a name, or None."""
    return word if is_name(word) else None


# Each key names the field of Job it sets, and turns its value into what it
# means, or None if the value is bad.
SETTINGS = {
    "prio": ("priority", parse_priority),
    "after": ("after", parse_point_in_time),
    "due": ("due", parse_point_in_time),
    "needs": ("needs", parse_skills),
    "on": ("on", parse_worker_name),
}


def add_setting(word, settings):
    """Add the setting that the word is to those of its line, by field."""
    key, _, value = word.partition("=")
    if key not in SETTINGS:
        raise TextFault(f"unknown setting {word}")
    field, parse = SETTINGS[key]
    if field in settings:
        raise TextFault(f"repeated setting {word}")
    settings[field] = parse(value)
    if settings[field] is None:
        raise TextFault(f"bad setting {word}")


def parse_dependencies_and_settings(words, spellings):
    """Return what follows the length: the dependencies and the settings."""
    dependencies = []
    settings = {}
    for word in words:
        if "=" in word:
            add_setting(word, settings)
        else:
            dependencies.append(resolve_dependency(word, spellings))
    return tuple(dict.fromkeys(dependencies)), settings


def parse_job(words, earlier_keys, spellings):
    """Check the words from left to right, so the leftmost fault is raised."""
    name = check_name(words[0])
    if name_key(name) in earlier_keys:
        raise TextFault(f"duplicate job {name}")
    if len(words) == 1:
        raise TextFault("no length")
    length = parse_length(words[1])
    if length is None:
        raise TextFault(f"bad length {words[1]}")
    dependencies, settings = parse_dependencies_and_settings(
        words[2:], spellings)
    return Job(name, length, dependencies, **settings)


def is_directive(words):
    """Tell whether the line with these words is not a job."""
    return words[0].startswith("@")


def split_words(line):
    """Return the words of the line, up to a comment."""
    return line.partition("#")[0].split()


def split_lines(text):
    """Return the number and the words of each line that is not blank."""
    numbered = enumerate(text.split("\n"), start=1)
    split = ((number, split_words(line)) for number, line in numbered)
    return [(number, words) for number, words in split if words]


def collect_spellings(lines):
    """Map the key of each job name to its spelling where it is introduced.

    Every line but a directive names a job, even if the line is faulty.
    """
    spellings = {}
    for _, words in lines:
        if not is_directive(words):
            spellings.setdefault(name_key(words[0]), words[0])
    return spellings


def check_no_cycle(jobs):
    cycle = find_cycle({job.name: job.dependencies for job in jobs})
    if cycle:
        raise TextFault(f"cycle {' '.join(cycle)}")


def check_workers_exist(jobs, team):
    """Raise the fault of the first job set on a worker there is none of."""
    keys = {worker.key for worker in team}
    for job in jobs:
        on = job.demand.on
        if on is not None and on not in keys:
            raise TextFault(f"unknown worker {job.on}")


def check_can_be_done(jobs, team):
    """Raise the fault of the first job that none of the workers can do."""
    for job in jobs:
        if not any(worker.can_do(job.demand) for worker in team):
            raise TextFault(f"no worker can do {job.name}")


class Contents:
    """What the lines of a text hold, each kind in the order of the text."""

    def __init__(self, spellings):
        self.jobs: list[Job] = []
        self.workers: list[Worker] = []  # those named in the text
        self.team: list[Worker] = []  # those who do the jobs, see make_team
        self.pauses: list[Pause] = []
        self._spellings = spellings
        self._job_keys = set()
        self._worker_keys = set()

    def add_line(self, words):
        if not is_directive(words):
            self._add_job(words)
        elif words[0] == "@worker":
            self._add_worker(words)
        elif words[0] == "@pause":
            self.pauses.append(parse_pause(words))
        else:
            raise TextFault(f"unknown directive {words[0]}")

    def _add_job(self, words):
        self.jobs.append(parse_job(words, self._job_keys, self._spellings))
        self._job_keys.add(name_key(self.jobs[-1].name))

    def _add_worker(self, words):
        self.workers.append(parse_worker(words, self._worker_keys))
        self._worker_keys.add(name_key(self.workers[-1].name))


def parse_lines(lines):
    """Return the contents of the lines.

    The fault of the first faulty line is raised.
    """
    contents = Contents(collect_spellings(lines))
    for number, words in lines:
        try:
            contents.add_line(words)
        except TextFault as fault:
            raise TextFault(f"line {number}: {fault}") from None
    return contents


def parse_text(text, worker_count):
    """Return the contents of the text, skipping blank lines.

    The worker_count, None if not given, limits the team, see make_team.
    A fault of a line comes first, then a job set on an unknown worker, then
    a job that no worker can do, and a cycle is searched for last.
    """
    contents = parse_lines(split_lines(text))
    contents.team = make_team(contents.workers, worker_count)
    check_workers_exist(contents.jobs, contents.team)
    check_can_be_done(contents.jobs, contents.team)
    check_no_cycle(contents.jobs)
    return contents
