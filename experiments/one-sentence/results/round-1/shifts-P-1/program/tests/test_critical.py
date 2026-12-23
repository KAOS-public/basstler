"""The chain that the command critical prints."""

import pytest

from test_faults import assert_fault
from test_plan import assert_prints, run


def assert_critical(text, *lines, options=()):
    assert_prints(run(text, "critical", *options), lines)


def test_the_example_of_the_requirement():
    assert_critical(
        "paint 20 build\nbuild 30\nwire 20 build\ntest 5 wire\n",
        "build 30",
        "wire 20",
        "test 5",
        "total 55",
    )


@pytest.mark.parametrize("text", ["", "\n  \n", "# only a comment\n", "@worker a"])
def test_text_without_jobs(text):
    assert_critical(text, "total 0")


def test_a_long_job_alone_beats_a_chain_of_more_jobs():
    assert_critical("a 1\nb 1 a\nc 1 b\nd 4\n", "d 4", "total 4")


@pytest.mark.parametrize(
    "text, names",
    [
        # The first job decides, not the last one.
        ("x 1 b\ny 1 a\na 1\nb 1\n", ["a", "y"]),
        # The same first job: the second one decides.
        ("a 1\nc 1 a\nb 1 a\n", ["a", "c"]),
        # The first difference decides, not a later one.
        ("a 1\nb 1 a\nc 1 a\ny 1 c\nz 1 b\n", ["a", "b", "z"]),
        # The order of the text, not that of the dependencies on a line.
        ("b 1\na 1\nc 1 a b\n", ["b", "c"]),
    ],
)
def test_equal_sums(text, names):
    lines = [f"{name} 1" for name in names]
    assert_critical(text, *lines, f"total {len(names)}")


def test_equal_sums_of_chains_with_different_numbers_of_jobs():
    assert_critical("a 2\nb 1\nc 1 b\n", "a 2", "total 2")
    assert_critical("b 1\na 2\nc 1 b\n", "b 1", "c 1", "total 2")


def test_names_and_lengths_are_printed_as_minutes_and_as_spelled():
    assert_critical("Dig 1h30m\nfill 5m DIG dig\n", "Dig 90", "fill 5", "total 95")


@pytest.mark.parametrize(
    "options", [(), ("--workers", "1"), ("--workers", "9"), ("--clock", "08:00")]
)
def test_settings_and_options_have_no_influence(options):
    assert_critical(
        "a 5 prio=0 after=500 due=1\nb 6 prio=9\nc 2 a\n",
        "a 5",
        "c 2",
        "total 7",
        options=options,
    )


def test_named_workers_and_skills_have_no_influence():
    assert_critical(
        "@worker x\n@worker y weld\na 5 needs=weld\nb 2 a\n",
        "a 5",
        "b 2",
        "total 7",
    )


def test_very_long_chain():
    count = 20000
    text = "".join(f"j{i} 1 j{i + 1}\n" for i in range(count)) + f"j{count} 1\n"
    lines = [f"j{i} 1" for i in range(count, -1, -1)]
    assert_critical(text, *lines, f"total {count + 1}")


@pytest.mark.parametrize(
    "text, message",
    [
        ("a 1 a", "cycle a a"),
        ("a 1 b", "line 1: unknown job b"),
        ("a 1 needs=weld", "no worker can do a"),
    ],
)
def test_faulty_text_is_reported_as_by_plan(text, message):
    assert_fault(run(text, "critical"), 1, message)


@pytest.mark.parametrize(
    "arguments, code, fault",
    [
        (["--workers", "0"], 2, "bad value for --workers"),
        (["extra"], 2, "unexpected argument extra"),
        (["--clock", "24:00"], 2, "bad value for --clock"),
    ],
)
def test_faulty_options_are_reported_as_by_plan(arguments, code, fault):
    assert_fault(run("@worker x\na 1", "critical", *arguments), code, fault)
