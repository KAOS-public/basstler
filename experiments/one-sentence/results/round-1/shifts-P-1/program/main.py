"""Command line:
python3 main.py plan|summary|critical|chart [<option> <value>]... < jobs.txt
or: python3 main.py why <job> [<option> <value>]... < jobs.txt

The options are --workers <n> and --clock <hh:mm>. Lines
`@worker <name> [<skill>]...` of the text may name the workers; then --workers
<n> means that only the first n of them are there. Lines
`@pause <start> <length>` set pauses in which no job runs. The command critical
takes the same options and lines, but its output does not depend on them. The
command why explains when the job starts in the plan. The command chart draws
the plan; only it also takes --step <length>, the time that one character of the
chart stands for.
"""

import heapq
import sys
from dataclasses import dataclass
from operator import attrgetter
from typing import Callable

from arguments import COMMON_OPTIONS, parse_words
from chain import chain_lines
from chart import DEFAULT_STEP, chart_lines
from cycles import check_cycles
from faults import Fault
from pauses import PAUSE_DIRECTIVE, Pause
from planner import last_end, plan
from reading import parse_text
from summary import summary_lines
from times import format_point
from why import find_job, why_lines
from workers import (
    all_workers,
    check_able_workers,
    check_known_workers,
)


def job_words(slot, workers, tell_worker, clock):
    """Return the words of the line that shows when a job is done."""
    worker = [workers[slot.worker - 1].label] if tell_worker else []
    start = format_point(slot.start, clock)
    end = format_point(slot.end, clock)
    late = ["late", slot.late] if slot.late else []
    return [start, end, slot.name, *worker, *late]


def pause_words(pause, clock):
    start = format_point(pause.start, clock)
    end = format_point(pause.end, clock)
    return [start, end, PAUSE_DIRECTIVE]


def plan_text(text, options):
    """Return the workers there are and the slots of the plan for them."""
    workers = all_workers(text.workers, options.get("--workers"))
    return workers, plan(text.jobs, workers, text.pauses)


def labels_of(workers):
    return [worker.label for worker in workers]


def print_lines(lines):
    for line in lines:
        print(line)


def print_plan(text, options):
    clock = options.get("--clock")
    # Only those who ask for workers or name them are told who does the job.
    tell_worker = bool(text.workers) or "--workers" in options
    workers, slots = plan_text(text, options)
    end = last_end(slots)
    shown = [pause for pause in text.pauses if pause.start < end]
    by_start = attrgetter("start")
    # No job starts when a pause does, so the two never compete for a place.
    for entry in heapq.merge(slots, sorted(shown, key=by_start), key=by_start):
        if isinstance(entry, Pause):
            print(*pause_words(entry, clock))
        else:
            print(*job_words(entry, workers, tell_worker, clock))


def print_summary(text, options):
    workers, slots = plan_text(text, options)
    clock = options.get("--clock")
    print_lines(summary_lines(slots, labels_of(workers), clock))


def print_critical(text, options):
    # Workers and pauses, however many and whichever: no matter here.
    print_lines(chain_lines(text.jobs))


def print_why(text, options, job):
    _, slots = plan_text(text, options)
    print_lines(why_lines(job, slots, options.get("--clock")))


def print_chart(text, options):
    workers, slots = plan_text(text, options)
    step = options.get("--step", DEFAULT_STEP)
    clock = options.get("--clock")
    labels = labels_of(workers)
    print_lines(chart_lines(slots, labels, text.pauses, step, clock))


@dataclass(frozen=True)
class Command:
    run: Callable  # called with the text, the options and, if taken, the job
    takes_job: bool = False
    options: tuple[str, ...] = COMMON_OPTIONS  # the names of those it takes


COMMANDS = {
    "plan": Command(print_plan),
    "summary": Command(print_summary),
    "critical": Command(print_critical),
    "why": Command(print_why, takes_job=True),
    "chart": Command(print_chart, options=(*COMMON_OPTIONS, "--step")),
}


def parse_arguments(arguments):
    """Return the command asked for, the options and the job's name, if any."""
    if not arguments:
        raise Fault("no command")
    name, *rest = arguments
    if name not in COMMANDS:
        raise Fault(f"unknown command {name}")
    command = COMMANDS[name]
    return command, *parse_words(rest, command.takes_job, command.options)


def find_jobs_asked_for(jobs, word):
    """Return the job that the word names in a list; none for no word."""
    return [] if word is None else [find_job(jobs, word)]


def report(fault, exit_code):
    print(f"error: {fault}", file=sys.stderr)
    return exit_code


def keep_bytes_as_written():
    """Let words that are not valid UTF-8 be quoted byte for byte."""
    for stream in (sys.stdin, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="surrogateescape")


def main(arguments):
    keep_bytes_as_written()
    try:
        command, options, job_word = parse_arguments(arguments)
    except Fault as fault:
        return report(fault, 2)
    try:
        text = parse_text(sys.stdin.read())
        asked = options.get("--workers")
        workers = all_workers(text.workers, asked)
        check_known_workers(text.jobs, workers)
        check_able_workers(text.jobs, workers)
        check_cycles(text.jobs)
    except Fault as fault:
        return report(fault, 1)
    try:
        # Needs the text, so it comes after all faults of the text.
        asked_for = find_jobs_asked_for(text.jobs, job_word)
    except Fault as fault:
        return report(fault, 2)
    command.run(text, options, *asked_for)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
