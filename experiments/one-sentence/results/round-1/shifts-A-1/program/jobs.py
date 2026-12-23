"""Reading the text of jobs, workers and pauses."""
from dataclasses import dataclass

from durations import parse_minutes_within
from names import check_name, name_key
from pauses import Pause
from settings import add_setting, parse_point_in_time
from workers import Demand, add_worker

LONGEST = 99999  # minutes


@dataclass(frozen=True)
class Job:
    name: str
    length: int
    dependencies: tuple  # each job once, in the order of the line
    priority: int = 5  # from 0 to 9, the highest has its turn first
    earliest_start: int | None = None  # the job must not start before this, if set
    due: int | None = None  # the time the job should have ended by, if any
    needs: frozenset = frozenset()  # keys of the skills the job takes
    on: str | None = None  # the only worker who may do the job, as written

    @property
    def demand(self):
        """Return what the job asks of its worker."""
        worker = None if self.on is None else name_key(self.on)
        return Demand(self.needs, worker)

    def minutes_late(self, end):
        """Return how long after its due time the job ends, 0 if it is not late."""
        return 0 if self.due is None else max(0, end - self.due)


def parse_text(text):
    """Return the jobs, the workers and the pauses, each in the order of the text.

    Raise ValueError if a line is faulty.
    """
    lines = split_lines(text)
    # Every other line names a job, even a faulty one or one further down.
    spellings = spellings_by_key(
        words[0] for _, words in lines if not is_directive(words))
    jobs = {}  # by the key of the name
    workers = {}  # by the key of the name
    pauses = []
    for number, words in lines:
        try:
            if is_directive(words):
                add_directive(workers, pauses, words)
            else:
                add_job(jobs, words, spellings)
        except ValueError as fault:
            raise ValueError(f"line {number}: {fault}") from None
    return list(jobs.values()), list(workers.values()), pauses


def is_directive(words):
    """Tell whether the words of a line are no job but start with an @ word."""
    return words[0].startswith("@")


def add_directive(workers, pauses, words):
    """Add what the @ line introduces to the workers or to the pauses."""
    directive, *rest = words
    if directive == "@worker":
        add_worker(workers, rest)
    elif directive == "@pause":
        pauses.append(parse_pause(rest))
    else:
        raise ValueError(f"unknown directive {directive}")


def parse_pause(words):
    """Return the pause of the words after @pause.

    The words are checked from left to right, so the first fault raises.
    """
    if not words:
        raise ValueError("no time")
    time_word, *rest = words
    start = parse_time(time_word)
    if not rest:
        raise ValueError("no length")
    length_word, *others = rest
    length = parse_length(length_word)
    if others:
        raise ValueError(f"unexpected word {others[0]}")
    return Pause(start, length)


def parse_time(word):
    try:
        return parse_point_in_time(word)
    except ValueError:
        raise ValueError(f"bad time {word}") from None


def spellings_by_key(names):
    """Map the key of each name to its spelling where it first stands."""
    spellings = {}
    for name in names:
        spellings.setdefault(name_key(name), name)
    return spellings


def split_lines(text):
    """Return the number and the words of every line that is not blank.

    A # starts a comment, which is no part of the words.
    """
    lines = []
    for number, line in enumerate(text.split("\n"), start=1):
        words = [word for word in line.partition("#")[0].split(" ") if word]
        if words:
            lines.append((number, words))
    return lines


def add_job(jobs, words, spellings):
    """Add the job of the line to jobs, which holds the earlier ones by key.

    The words are checked from left to right, so the first fault raises.
    """
    name, *rest = words
    check_name(name)
    if name_key(name) in jobs:
        raise ValueError(f"duplicate job {name}")
    if not rest:
        raise ValueError("no length")
    length_word, *others = rest
    length = parse_length(length_word)
    dependencies, settings = parse_after_length(others, spellings)
    jobs[name_key(name)] = Job(name, length, dependencies, **settings)


def parse_after_length(words, spellings):
    """Return the dependencies and the fields that the settings set."""
    dependencies = []
    settings = {}
    for word in words:
        if "=" in word:
            add_setting(settings, word)
        else:
            dependencies.append(find_job_name(word, spellings))
    return tuple(dict.fromkeys(dependencies)), settings


def find_job_name(word, spellings):
    """Return the job that word means, spelled as on the job's own line."""
    check_name(word)
    key = name_key(word)
    if key not in spellings:
        raise ValueError(f"unknown job {word}")
    return spellings[key]


def parse_length(word):
    try:
        return parse_minutes_within(word, 1, LONGEST)
    except ValueError:
        raise ValueError(f"bad length {word}") from None
