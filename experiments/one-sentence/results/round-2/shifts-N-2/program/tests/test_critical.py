import pytest

from running import assert_fault, assert_output, run_command


def assert_critical(text, *lines, arguments=()):
    assert_output(run_command(text, ["critical", *arguments]), lines)


def test_example_of_the_requirement():
    assert_critical(
        "paint 20 build\nbuild 30\nwire 20 build\ntest 5 wire",
        "build 30", "wire 20", "test 5", "total 55",
    )


@pytest.mark.parametrize("text", ["", "\n# nothing\n", "@worker Anna"])
def test_text_without_jobs(text):
    assert_critical(text, "total 0")


def test_greatest_sum_beats_most_jobs():
    assert_critical("a 1\nb 1 a\nc 1 b\nd 10", "d 10", "total 10")


def test_earliest_first_job_wins_a_tie():
    assert_critical(
        "d 1 c\nb 5\nc 5\na 1 b", "b 5", "a 1", "total 6",
    )


def test_earliest_later_job_wins_a_tie():
    # The order of the dependents in the text counts, not their names.
    assert_critical(
        "s 1\ny 2 s\nx 2 s\nz 3 x\nw 3 y", "s 1", "y 2", "w 3", "total 6",
    )


def test_tie_between_chains_of_different_size():
    assert_critical("a 1\nc 5 a\nb 2 a\nd 3 b", "a 1", "c 5", "total 6")


def test_only_a_direct_dependency_continues_the_chain():
    assert_critical(
        "c 1 a b\nb 1 a\na 1", "a 1", "b 1", "c 1", "total 3",
    )


def test_settings_and_options_have_no_influence():
    assert_critical(
        "a 1h prio=0 after=5h due=1\nb 30m A needs=x\n@worker w x",
        "a 60", "b 30", "total 90",
        arguments=["--clock", "23:59"],
    )
    assert_critical(
        "a 5\nb 7", "b 7", "total 7", arguments=["--workers", "9"],
    )


def test_names_are_spelled_as_their_own_lines_do():
    assert_critical("Build 3\npaint 2 BUILD", "Build 3", "paint 2", "total 5")


def test_long_chain():
    count = 5000
    text = "\n".join(f"j{n} 1 j{n + 1}" for n in range(count)) + f"\nj{count} 1"
    lines = [f"j{n} 1" for n in range(count, -1, -1)]
    assert_critical(text, *lines, f"total {count + 1}")


@pytest.mark.parametrize(
    "text, arguments, code, fault",
    [
        ("a", [], 1, b"line 1: no length"),
        ("a 1 a", [], 1, b"cycle a a"),
        ("a 1 needs=x", [], 1, b"no worker can do a"),
        ("@worker v\n@worker w\na 1 on=w", ["--workers", "1"], 1,
         b"unknown worker w"),
        ("a", ["--workers", "0"], 2, b"bad value for --workers"),
    ],
)
def test_faults(text, arguments, code, fault):
    assert_fault(run_command(text, ["critical", *arguments]), code, fault)
