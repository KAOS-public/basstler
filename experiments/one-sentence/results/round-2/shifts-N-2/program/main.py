"""Command line: python3 main.py <command> [options] < jobs.txt

The commands are plan, summary, critical, why <job> and chart. The options are
--workers <n>, --clock <hh:mm> and --step <length>.
"""

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from operator import itemgetter

from arguments import ArgumentError, parse_arguments
from chart import chart_rows
from critical import critical_chain
from jobs import JobError, parse_text, workers_for
from names import name_key
from plan import plan_jobs
from times import show_point


def plan_for(text, options):
    """Return the workers who are there and the slots of their plan."""
    workers = workers_for(text.workers, options.workers)
    return workers, plan_jobs(text.jobs, workers, text.pauses)


def plan_lines(text, options):
    workers, slots = plan_for(text, options)
    shown = workers if text.workers or options.workers is not None else None
    end = end_of(slots)
    lines = [
        (slot.start, plan_line(slot, options.clock, shown)) for slot in slots
    ]
    lines += [
        (pause.start, pause_line(pause, options.clock))
        for pause in text.pauses
        if pause.start < end
    ]
    # Sorting is stable: equal starts keep the order they have here.
    return [line for _, line in sorted(lines, key=itemgetter(0))]


def end_of(slots):
    """Return when the last job ends, 0 if there is none."""
    return max((slot.end for slot in slots), default=0)


def pause_line(pause, clock):
    start = show_point(pause.start, clock)
    end = show_point(pause.end, clock)
    return f"{start} {end} @pause"


def plan_line(slot, clock, workers):
    """Return the line of the slot; without workers, none is shown."""
    start = show_point(slot.start, clock)
    end = show_point(slot.end, clock)
    line = f"{start} {end} {slot.name}"
    if workers:
        line += f" {workers[slot.worker - 1].name}"
    if slot.minutes_late:
        line += f" late {slot.minutes_late}"
    return line


def summary_lines(text, options):
    workers, slots = plan_for(text, options)
    end = end_of(slots)
    busy = busy_times(slots, len(workers))
    return [
        f"jobs {len(text.jobs)}",
        f"end {show_point(end, options.clock)}",
        f"work {sum(busy)}",
        *[
            f"worker {worker.name} busy {time} idle {end - time}"
            for worker, time in zip(workers, busy)
        ],
        f"late {sum(1 for slot in slots if slot.minutes_late)}",
    ]


def busy_times(slots, workers):
    """Return the minutes of work of each worker, in the workers' order."""
    busy = [0] * workers
    for slot in slots:
        busy[slot.worker - 1] += slot.end - slot.start
    return busy


def critical_lines(text, options):
    """Return the lines of the critical chain; no option changes them."""
    chain = critical_chain(text.jobs)
    return [
        *[f"{job.name} {job.length}" for job in chain],
        f"total {sum(job.length for job in chain)}",
    ]


def why_lines(text, options):
    """Return the lines that explain when the job of the options starts."""
    job = find_job(text.jobs, options.job)
    _, slots = plan_for(text, options)
    slot_of = {slot.name: slot for slot in slots}
    start = slot_of[job.name].start
    reasons = [
        (f"{name} ends", slot_of[name].end) for name in job.dependencies
    ]
    if job.after is not None:
        reasons.append(("after", job.after))
    ready = max((minute for _, minute in reasons), default=0)
    points = [("start", start), *reasons, ("ready", ready)]
    return [
        *[
            f"{label} {show_point(minute, options.clock)}"
            for label, minute in points
        ],
        f"delay {start - ready}",
    ]


def chart_lines(text, options):
    workers, slots = plan_for(text, options)
    end = end_of(slots)
    first = show_point(0, options.clock)
    last = show_point(end, options.clock)
    heading = f"from {first} to {last} step {options.step}"
    if not text.jobs:
        return [heading]
    rows = chart_rows(slots, len(workers), text.pauses, end, options.step)
    width = max(len(worker.name) for worker in workers)
    return [
        heading,
        *[
            f"{worker.name:<{width}} {row}"
            for worker, row in zip(workers, rows)
        ],
    ]


def find_job(jobs, word):
    """Return the job named by the word of the arguments."""
    key = name_key(word)
    job = next((job for job in jobs if name_key(job.name) == key), None)
    if job is None:
        raise ArgumentError(f"unknown job {word}")
    return job


@dataclass(frozen=True)
class Command:
    # Turns the checked text and the options into the lines to print. It may
    # raise ArgumentError for an argument that does not suit the text.
    lines: Callable
    takes_job: bool = False  # whether a job's name is one of its arguments


COMMANDS = {
    "plan": Command(plan_lines),
    "summary": Command(summary_lines),
    "critical": Command(critical_lines),
    "why": Command(why_lines, takes_job=True),
    "chart": Command(chart_lines),
}


def main(arguments):
    """Run the command and return the exit code."""
    try:
        command, options = parse_arguments(arguments, COMMANDS)
    except ArgumentError as error:
        return refuse_arguments(error)
    try:
        text = parse_text(read_text(), options.workers)
    except JobError as error:
        print_fault(str(error).encode("utf-8", "surrogateescape"))
        return 1
    try:
        lines = COMMANDS[command].lines(text, options)
    except ArgumentError as error:
        return refuse_arguments(error)
    for line in lines:
        print(line)
    return 0


def refuse_arguments(error):
    """Print the fault of the arguments and return its exit code."""
    print_fault(os.fsencode(str(error)))
    return 2


def read_text():
    """Read standard input, keeping bytes that are not UTF-8 as they are."""
    sys.stdin.reconfigure(encoding="utf-8", errors="surrogateescape")
    return sys.stdin.read()


def print_fault(fault):
    """Print the fault, given as bytes, on one line of standard error."""
    one_line = fault.replace(b"\n", b"\\n")
    sys.stderr.buffer.write(b"error: " + one_line + b"\n")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
