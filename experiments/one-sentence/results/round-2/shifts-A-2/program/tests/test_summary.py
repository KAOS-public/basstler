import pytest

from test_faults import assert_argument_fault, assert_fault
from test_plan import assert_output


def summary(jobs, end, work, *busy, late=0):
    """Return the expected output; busy has one number for each worker."""
    lines = [f"jobs {jobs}", f"end {end}", f"work {work}"]
    lines += [f"worker {worker} busy {minutes} idle {end - minutes}"
              for worker, minutes in enumerate(busy, start=1)]
    lines.append(f"late {late}")
    return "".join(f"{line}\n" for line in lines)


def test_example():
    assert_output(
        "build 40\nsweep 20\npaint 20 build\n",
        "jobs 3\nend 60\nwork 80\n"
        "worker 1 busy 60 idle 0\nworker 2 busy 20 idle 40\nlate 0\n",
        "summary", "--workers", "2")


@pytest.mark.parametrize(
    "text, options, expected",
    [
        ("a 3\nb 4 a\n", (), summary(2, 7, 7, 7)),
        ("", (), summary(0, 0, 0, 0)),
        ("# nothing\n\n", ("--workers", "3"), summary(0, 0, 0, 0, 0, 0)),
        # Workers without a job have their lines too.
        ("a 5\n", ("--workers", "3"), summary(1, 5, 5, 5, 0, 0)),
        # Time spent waiting between jobs is idle.
        ("a 2\nb 1 a\nc 3 a\n", ("--workers", "2"), summary(3, 5, 6, 5, 1)),
        # The last job to end need not be the last to start.
        ("a 9\nb 1\nc 1\n", ("--workers", "2"), summary(3, 9, 11, 9, 2)),
        ("a 1h30m\nb 2h prio=9\n", (), summary(2, 210, 210, 210)),
    ],
)
def test_summary(text, options, expected):
    assert_output(text, expected, "summary", *options)


@pytest.mark.parametrize(
    "text, fault",
    [("a\n", "line 1: no length"), ("a 1 a\n", "cycle a a")],
)
def test_summary_text_fault(text, fault):
    assert_fault(text, fault, "summary")


def test_summary_argument_fault():
    assert_argument_fault(
        "a 1\n", ("summary", "--workers", "0"), "bad value for --workers")
