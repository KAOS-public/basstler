"""Command line entry: python3 main.py <command> [<options>] < jobs.txt

The commands are plan, summary, critical, why <job> and chart; the options are
--workers <n>, --clock <hh:mm> and --step <length>, the last one setting the
minutes per character of chart. Lines "@worker <name> [<skill> ...]" in the text name
the workers, and then --workers <n> means that only the first n of them are
there. Lines
"@pause <start> <length>" set pauses. Workers, pauses and options have no
influence on what critical prints.
"""

import sys

from chart import draw_rows
from clock import time_writer
from command_line import ArgumentFault, parse_command_line
from critical import critical_chain
from jobs import parse_text
from names import TextFault, name_key
from planner import busy_minutes, plan


DEFAULT_STEP = 15  # minutes per character of the chart


def last_end(planned):
    """Return when the last of the planned jobs ends, or 0 without any."""
    return max((job.end for job in planned), default=0)


def format_line(entry, label, write_time):
    """Write the line of a job or a pause, the label following its times."""
    return f"{write_time(entry.start)} {write_time(entry.end)} {label}\n"


def job_label(job, worker):
    """Return what names the job; the worker is None if not to be shown."""
    shown = "" if worker is None else f" {worker}"
    late = f" late {job.minutes_late}" if job.minutes_late else ""
    return f"{job.name}{shown}{late}"


def format_plan(contents, options):
    """Show the workers only if they are named or their number was given.

    Pauses stand among the jobs if they start before the last job ends.
    """
    workers = contents.team
    with_worker = bool(contents.workers) or "--workers" in options
    planned = plan(contents.jobs, workers, contents.pauses)
    end = last_end(planned)
    entries = [
        (job, job_label(
            job, workers[job.worker - 1].name if with_worker else None))
        for job in planned]
    entries += [
        (pause, "@pause") for pause in contents.pauses if pause.start < end]
    # The sort is stable: jobs and pauses keep their order at equal starts.
    entries.sort(key=lambda entry: entry[0].start)
    write_time = time_writer(options.get("--clock"))
    return "".join(
        format_line(entry, label, write_time) for entry, label in entries)


def format_worker_line(worker, busy, end):
    return f"worker {worker} busy {busy} idle {end - busy}\n"


def format_summary(contents, options):
    """Total up the plan: the whole, every worker, then the late jobs."""
    jobs = contents.jobs
    workers = contents.team
    planned = plan(jobs, workers, contents.pauses)
    end = last_end(planned)
    work = sum(job.length for job in jobs)
    write_time = time_writer(options.get("--clock"))
    totals = f"jobs {len(jobs)}\nend {write_time(end)}\nwork {work}\n"
    busy = busy_minutes(planned, len(workers))
    worker_lines = "".join(
        format_worker_line(worker.name, minutes, end)
        for worker, minutes in zip(workers, busy.values()))
    late = sum(1 for job in planned if job.minutes_late)
    return f"{totals}{worker_lines}late {late}\n"


def format_critical(contents, options):
    """List the critical chain and its sum; only the jobs matter."""
    chain = critical_chain(contents.jobs)
    lines = "".join(f"{job.name} {job.length}\n" for job in chain)
    return f"{lines}total {sum(job.length for job in chain)}\n"


def find_job(jobs, word):
    """Return the job that the word of the arguments names."""
    for job in jobs:
        if name_key(job.name) == name_key(word):
            return job
    raise ArgumentFault(f"unknown job {word}")


def format_why(contents, options, word):
    """Explain when the job starts: what it waits for, and the delay after."""
    job = find_job(contents.jobs, word)
    planned = {
        entry.name: entry
        for entry in plan(contents.jobs, contents.team, contents.pauses)}
    start = planned[job.name].start
    waits = [(f"{name} ends", planned[name].end) for name in job.dependencies]
    if job.after is not None:
        waits.append(("after", job.after))
    ready = max((minute for _, minute in waits), default=0)
    times = [("start", start), *waits, ("ready", ready)]
    write_time = time_writer(options.get("--clock"))
    lines = "".join(
        f"{label} {write_time(minute)}\n" for label, minute in times)
    return f"{lines}delay {start - ready}\n"


def format_chart(contents, options):
    """Draw the plan: the time it spans, then a line for every worker."""
    workers = contents.team
    planned = plan(contents.jobs, workers, contents.pauses)
    end = last_end(planned)
    step = options.get("--step", DEFAULT_STEP)
    write_time = time_writer(options.get("--clock"))
    header = f"from {write_time(0)} to {write_time(end)} step {step}\n"
    rows = draw_rows(planned, workers, contents.pauses, end, step)
    return header + "".join(rows)


# Each command turns the checked contents of the text, the options and the
# job name, if it takes one, into the text to print.
COMMANDS = {
    "plan": format_plan,
    "summary": format_summary,
    "critical": format_critical,
    "why": format_why,
    "chart": format_chart,
}
# The commands that take the name of a job.
JOB_COMMANDS = {"why"}


def report(fault, exit_code):
    print(f"error: {fault}", file=sys.stderr)
    return exit_code


def main(arguments):
    # Bytes that are not text pass through, so words are quoted as written.
    sys.stdin.reconfigure(errors="surrogateescape")
    sys.stderr.reconfigure(errors="surrogateescape")
    try:
        command, job_names, options = parse_command_line(
            arguments, COMMANDS, JOB_COMMANDS)
    except ArgumentFault as fault:
        return report(fault, 2)
    try:
        contents = parse_text(sys.stdin.read(), options.get("--workers"))
    except TextFault as fault:
        return report(fault, 1)
    try:
        output = COMMANDS[command](contents, options, *job_names)
    except ArgumentFault as fault:
        return report(fault, 2)
    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
