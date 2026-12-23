"""How the text is read: line by line, each a job or a directive."""

from dataclasses import dataclass

from faults import Fault
from jobs import Job, parse_job
from names import name_key
from pauses import PAUSE_DIRECTIVE, Pause, add_pause
from workers import WORKER_DIRECTIVE, Worker, add_worker

DIRECTIVE_MARK = "@"  # a line whose first word starts with it is no job


@dataclass(frozen=True)
class Text:
    """What the text says, each list in the order of the lines."""

    jobs: list[Job]
    workers: list[Worker]  # the named ones
    pauses: list[Pause]


def words_of(line):
    """Return the words of a line, without its comment."""
    content, _, _ = line.partition("#")
    return content.split()


def is_directive(words):
    return words[0].startswith(DIRECTIVE_MARK)


def read_directive(words, workers, pauses):
    """Add what a directive line says to the workers or the pauses."""
    directive, *rest = words
    if directive == WORKER_DIRECTIVE:
        add_worker(rest, workers)
    elif directive == PAUSE_DIRECTIVE:
        add_pause(rest, pauses)
    else:
        raise Fault(f"unknown directive {directive}")


def job_spellings(lines):
    """Map the key of each job named by a line to its spelling there."""
    # A faulty line still names a job, so that others may depend on it.
    return {
        name_key(words[0]): words[0]
        for words in lines
        if words and not is_directive(words)
    }


def parse_text(text):
    """Return what the text says, or raise the fault of its first bad line."""
    lines = [words_of(line) for line in text.split("\n")]
    spellings = job_spellings(lines)
    jobs = {}
    workers = {}
    pauses = []
    for number, words in enumerate(lines, start=1):
        if not words:
            continue
        try:
            if is_directive(words):
                read_directive(words, workers, pauses)
            else:
                job = parse_job(words, jobs, spellings)
                jobs[name_key(job.name)] = job
        except Fault as fault:
            raise Fault(f"line {number}: {fault}") from fault
    return Text(list(jobs.values()), list(workers.values()), pauses)
