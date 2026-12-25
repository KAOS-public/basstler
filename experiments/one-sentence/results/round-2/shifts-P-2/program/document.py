"""The text and how it is read, line by line."""

from dataclasses import dataclass

from faults import Fault
from jobs import Job, parse_job
from names import name_key
from pauses import Pause, parse_pause
from workers import Worker, add_worker, is_directive


@dataclass(frozen=True)
class Document:
    jobs: list[Job]  # in the order of the text
    workers: list[Worker]  # the named ones in the order of the text, if any
    pauses: list[Pause]  # in the order of the text


def split_words(line):
    """Return the words of a line, without its comment."""
    return line.partition("#")[0].split()


def job_spellings(lines):
    """Map the key of each job's name to the spelling on its line."""
    return {
        name_key(words[0]): words[0]
        for words in lines
        if words and not is_directive(words[0])
    }


def add_directive(words, workers, pauses):
    """Add what a line that is not a job introduces."""
    if words[0] == "@worker":
        add_worker(words, workers)
    elif words[0] == "@pause":
        pauses.append(parse_pause(words))
    else:
        raise Fault(f"unknown directive {words[0]}")


def parse_document(text):
    """Read the lines in their order, skipping blank ones."""
    lines = [split_words(line) for line in text.split("\n")]
    # Faulty lines name jobs too, so the names are gathered before parsing.
    spellings = job_spellings(lines)
    jobs = {}
    workers = {}
    pauses = []
    for number, words in enumerate(lines, start=1):
        if not words:
            continue
        try:
            if is_directive(words[0]):
                add_directive(words, workers, pauses)
            else:
                job = parse_job(words, jobs, spellings)
                jobs[name_key(job.name)] = job
        except Fault as fault:
            raise Fault(f"line {number}: {fault}") from None
    return Document(
        list(jobs.values()), list(workers.values()), pauses
    )
