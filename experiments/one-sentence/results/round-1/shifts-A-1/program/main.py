"""Command line: python3 main.py <command> [--workers <n>] [--clock <hh:mm>] < jobs.txt

The commands are plan, summary, critical, why <job> and chart. Only chart also
takes [--step <length>].
"""
import os
import sys

from backlog import check_no_cycle
from chains import critical_chain
from chart import format_chart
from clock import show_time
from jobs import parse_text
from options import CHART_OPTIONS, parse_options
from schedule import plan
from why import UnknownJobError, format_why
from workers import check_all_can_be_done, check_named_workers_exist, make_crew


def format_plan(jobs, crew, pauses, options):
    entries = []  # (start, end, what stands after the times)
    last_end = 0
    for start, end, job, worker in plan(jobs, crew.workers, pauses):
        name = f" {crew.workers[worker - 1].name}" if crew.shown_in_plan else ""
        entries.append((start, end, f"{job.name}{name}{late_note(job, end)}"))
        last_end = max(last_end, end)
    entries += [(pause.start, pause.end, "@pause")
                for pause in pauses if pause.start < last_end]
    # The sort is stable: jobs stay by worker, pauses in the order of the text.
    entries.sort(key=lambda entry: entry[0])
    return "".join(
        f"{show_time(start, options.clock)} {show_time(end, options.clock)} {rest}\n"
        for start, end, rest in entries)


def late_note(job, end):
    """Return what the line of a job in the plan says about its lateness."""
    minutes = job.minutes_late(end)  # a length, so the clock does not apply
    return f" late {minutes}" if minutes else ""


def format_summary(jobs, crew, pauses, options):
    busy = dict.fromkeys(range(1, len(crew.workers) + 1), 0)
    last_end = 0
    late = 0
    for _, end, job, worker in plan(jobs, crew.workers, pauses):
        busy[worker] += job.length
        last_end = max(last_end, end)
        late += job.minutes_late(end) > 0
    lines = [f"jobs {len(jobs)}\n", f"end {show_time(last_end, options.clock)}\n",
             f"work {sum(busy.values())}\n"]
    for worker, minutes in zip(crew.workers, busy.values()):
        lines.append(f"worker {worker.name} busy {minutes} idle {last_end - minutes}\n")
    lines.append(f"late {late}\n")
    return "".join(lines)


def format_critical(jobs, crew, pauses, options):
    # Lengths only, so neither the crew, the pauses nor the clock applies.
    chain = critical_chain(jobs)
    lines = [f"{job.name} {job.length}\n" for job in chain]
    lines.append(f"total {sum(job.length for job in chain)}\n")
    return "".join(lines)


# Each command turns the checked jobs, crew, pauses and options into its output.
COMMANDS = {"plan": format_plan, "summary": format_summary,
            "critical": format_critical, "why": format_why, "chart": format_chart}
COMMANDS_WITH_JOB = {"why"}  # these take the name of a job as an argument
OWN_OPTIONS = {"chart": CHART_OPTIONS}  # beyond those of every command


def parse_arguments(arguments):
    """Return the command's function and the options; raise ValueError on a fault."""
    if not arguments:
        raise ValueError("no command")
    command, *rest = arguments
    if command not in COMMANDS:
        raise ValueError(f"unknown command {command}")
    options = parse_options(rest, command in COMMANDS_WITH_JOB,
                            OWN_OPTIONS.get(command, ()))
    return COMMANDS[command], options


def read_input(text, options):
    """Return jobs, crew and pauses; check the whole text, the same way for every command."""
    jobs, named, pauses = parse_text(text)
    # The faults of the crew go before a cycle.
    crew = make_crew(named, options.workers)
    check_named_workers_exist(jobs, crew)
    check_all_can_be_done(jobs, crew)
    check_no_cycle(jobs)
    return jobs, crew, pauses


def report(fault):
    """Print the fault as one line, with the bytes of its words unchanged."""
    message = str(fault).replace("\n", "\\n")  # an argument may hold newlines
    sys.stderr.buffer.write(os.fsencode(f"error: {message}\n"))


def main(arguments):
    try:
        command, options = parse_arguments(arguments)
    except ValueError as fault:
        report(fault)
        return 2
    try:
        # Not sys.stdin.read(): bytes that do not decode must reach the checks.
        text = os.fsdecode(sys.stdin.buffer.read())
        jobs, crew, pauses = read_input(text, options)
        output = command(jobs, crew, pauses, options)
    except ValueError as fault:
        report(fault)
        return 1
    except UnknownJobError as fault:  # the text is sound, the argument is not
        report(fault)
        return 2
    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
