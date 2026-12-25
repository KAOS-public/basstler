"""Command line: python3 main.py <command> [<job>] [<option> <value>]...

The commands are plan, summary, chart, critical and why. The last one also
takes a job's name, which may stand before, between or after the options.
The options are --workers <n>, --clock <hh:mm> and --step <length>, which
sets the minutes per character of chart and matters to it alone. The text comes from the
standard input; its @worker lines, if any, name the workers, of whom --workers
then lets only the first n be there, and its @pause lines set times at which
no job runs.
The options have no influence on the chain that critical prints.
"""

import sys
from dataclasses import replace
from functools import partial

from chain import chain_lines, critical_chain
from chart import DEFAULT_STEP, chart_lines
from cycles import check_no_cycle
from document import parse_document
from faults import Fault
from options import parse_options
from planner import plan_slots
from summary import last_end, summary_lines
from times import format_point
from why import find_job, why_lines
from workers import (
    Worker,
    check_all_jobs_can_be_done,
    check_all_workers_exist,
)


def format_slot(slot, labels, show_worker, write_point):
    start, end = write_point(slot.start), write_point(slot.end)
    line = f"{start} {end} {slot.job.name}"
    if show_worker:
        line += f" {labels[slot.worker - 1]}"
    late = slot.late_minutes()
    return f"{line} late {late}" if late else line


def format_pause(pause, write_point):
    return f"{write_point(pause.start)} {write_point(pause.end)} @pause"


def all_workers(named_workers, options):
    """Return the workers of the text or, if it has none, numbered ones."""
    if named_workers:
        return named_workers
    count = options.get("--workers", 1)
    return [Worker(number) for number in range(1, count + 1)]


def worker_labels(named_workers, options):
    """Return what the output calls each worker, in their order."""
    return [worker.label for worker in all_workers(named_workers, options)]


def without_missing_workers(document, options):
    """Keep only the first --workers of the named workers, if it is given."""
    # A slice up to None, which stands for no option, keeps them all.
    present = document.workers[:options.get("--workers")]
    return replace(document, workers=present)


def point_writer(options):
    """Return what every command must write its points in time with."""
    return partial(format_point, clock=options.get("--clock"))


def document_slots(document, options):
    workers = all_workers(document.workers, options)
    return plan_slots(document.jobs, workers, document.pauses)


def plan_output(document, options):
    slots = document_slots(document, options)
    labels = worker_labels(document.workers, options)
    show_worker = bool(document.workers) or "--workers" in options
    write_point = point_writer(options)
    lines = [
        (slot.start, format_slot(slot, labels, show_worker, write_point))
        for slot in slots
    ]
    end = last_end(slots)
    lines += [
        (pause.start, format_pause(pause, write_point))
        for pause in document.pauses
        if pause.start < end
    ]
    # The sort is stable: pauses with one start stay in the order of the text.
    return [line for _, line in sorted(lines, key=lambda line: line[0])]


def summary_output(document, options):
    slots = document_slots(document, options)
    labels = worker_labels(document.workers, options)
    return summary_lines(slots, labels, point_writer(options))


def chart_output(document, options):
    slots = document_slots(document, options)
    labels = worker_labels(document.workers, options)
    step = options.get("--step", DEFAULT_STEP)
    write_point = point_writer(options)
    return chart_lines(slots, labels, document.pauses, step, write_point)


def critical_output(document, options):
    """The options do not matter: only lengths and dependencies count."""
    return chain_lines(critical_chain(document.jobs))


def why_output(document, options, job):
    slots = document_slots(document, options)
    return why_lines(job, slots, point_writer(options))


# Each command with what makes its output lines from the text and the options.
COMMANDS = {
    "plan": plan_output,
    "summary": summary_output,
    "chart": chart_output,
    "critical": critical_output,
}
# The same for the commands about one job, which is passed to them too.
JOB_COMMANDS = {"why": why_output}


def parse_arguments(arguments):
    """Return the command, options and job name of a faultless command line.

    The name is None for a command that takes none.
    """
    if not arguments:
        raise Fault("no command")
    command, *rest = arguments
    if command not in COMMANDS and command not in JOB_COMMANDS:
        raise Fault(f"unknown command {command}")
    return command, *parse_options(rest, command in JOB_COMMANDS)


def read_document(options):
    """Read the text and return it, without the missing workers, if faultless.

    All lines are checked, but only the present workers can do jobs.
    """
    document = parse_document(sys.stdin.read())
    document = without_missing_workers(document, options)
    workers = all_workers(document.workers, options)
    check_all_workers_exist(document.jobs, workers)
    check_all_jobs_can_be_done(document.jobs, workers)
    check_no_cycle(document.jobs)
    return document


def output_maker(command, jobs, job_word):
    """Return what makes the output lines of the command."""
    if job_word is None:
        return COMMANDS[command]
    return partial(JOB_COMMANDS[command], job=find_job(jobs, job_word))


def report(fault, exit_code):
    print(f"error: {fault}", file=sys.stderr)
    return exit_code


def main(arguments):
    try:
        command, options, job_word = parse_arguments(arguments)
    except Fault as fault:
        return report(fault, 2)
    try:
        document = read_document(options)
    except Fault as fault:
        return report(fault, 1)
    try:
        # Only the text tells whether there is such a job.
        make_output = output_maker(command, document.jobs, job_word)
    except Fault as fault:
        return report(fault, 2)
    for line in make_output(document, options):
        print(line)
    return 0


def keep_bytes_as_written():
    """Let words that are not valid UTF-8 be quoted byte for byte."""
    for stream in (sys.stdin, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="surrogateescape")


if __name__ == "__main__":
    keep_bytes_as_written()
    sys.exit(main(sys.argv[1:]))
