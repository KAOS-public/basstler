"""Command line: `python3 main.py <command> [--workers <n>] [--clock <hh:mm>]
[--step <length>]`, where the command is `plan`, `summary`, `critical`, `chart` or
`why <job>`.

The jobs, named workers and pauses are read from standard input.
"""

import sys

from chain import critical_chain, format_chain
from chart import format_chart
from faults import ArgumentFault, Fault
from jobs import parse_text
from options import read_options
from plan import format_plan, plan_jobs
from summary import format_summary
from why import find_job, format_why


def names_of(workers):
    return tuple(worker.name for worker in workers)


def planned(text, options):
    """The workers and the slots of the plan."""
    workers = text.crew(options.workers)
    return workers, plan_jobs(text.jobs, workers, text.pauses)


def run_plan(text, options):
    workers, slots = planned(text, options)
    show_workers = options.workers is not None or bool(text.workers)
    names = names_of(workers) if show_workers else None
    return format_plan(slots, names, options.clock, text.pauses)


def run_summary(text, options):
    workers, slots = planned(text, options)
    return format_summary(slots, names_of(workers), options.clock)


def run_critical(text, options):
    """Neither workers nor options have any influence."""
    return format_chain(critical_chain(text.jobs))


def run_chart(text, options):
    workers, slots = planned(text, options)
    names = names_of(workers)
    return format_chart(slots, names, text.pauses, options.step, options.clock)


def run_why(text, options):
    job = find_job(text.jobs, options.job)
    _, slots = planned(text, options)
    return format_why(job, slots, options.clock)


# Each command gets the checked text and the options, and returns what to print.
COMMANDS = {
    "plan": run_plan,
    "summary": run_summary,
    "critical": run_critical,
    "why": run_why,
    "chart": run_chart,
}
# The commands that take the name of a job as an argument.
JOB_COMMANDS = {"why"}


def read_command(arguments):
    """The function for the command named first, and the options after it."""
    if not arguments:
        raise ArgumentFault("no command")
    name, *rest = arguments
    if name not in COMMANDS:
        raise ArgumentFault(f"unknown command {name}")
    return COMMANDS[name], read_options(rest, name in JOB_COMMANDS)


def format_fault(fault):
    """The one line for a fault. An argument may hold line breaks: escape them."""
    message = str(fault).replace("\r", "\\r").replace("\n", "\\n")
    return f"error: {message}\n"


def set_up_streams():
    """Let any bytes through unchanged, so that words are quoted as written.

    Lines of input may end in any of the usual ways.
    """
    as_written = {"encoding": "utf-8", "errors": "surrogateescape"}
    sys.stdin.reconfigure(newline=None, **as_written)
    sys.stderr.reconfigure(**as_written)


def main(argv=None):
    """Run one command and return the exit code."""
    set_up_streams()
    try:
        command, options = read_command(sys.argv[1:] if argv is None else argv)
        text = parse_text(sys.stdin.read(), options.workers)
        output = command(text, options)
    except Fault as fault:
        sys.stderr.write(format_fault(fault))
        return fault.exit_code
    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
