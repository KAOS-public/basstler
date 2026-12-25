import pytest

from running import assert_output, run_command


def run(text):
    return run_command(text, ["plan"])


def assert_plan(text, *lines):
    assert_output(run(text), lines)


def test_dependency_on_a_later_line():
    assert_plan("paint 20 build\nbuild 30\n", "0 30 build", "30 50 paint")


@pytest.mark.parametrize("text", ["", "\n", "   \n\n  "])
def test_empty_text_prints_nothing(text):
    assert_plan(text)


def test_example_of_long_chains_first():
    assert_plan(
        "sweep 25\nbuild 10\npaint 20 build\n",
        "0 10 build", "10 35 sweep", "35 55 paint",
    )


def test_equal_chains_go_in_the_order_of_the_text():
    # a and d both have 4 left; c, first in the text, cannot start yet.
    assert_plan(
        "c 1 a\nb 2\na 3\nd 4\n",
        "0 3 a", "3 7 d", "7 9 b", "9 10 c",
    )


def test_remaining_chain_takes_the_longest_way_not_all_followers():
    # a: 1 + 5 = 6, although all after it add up to 11; b: 7.
    assert_plan(
        "a 1\nx 5 a\ny 5 a\nb 7\n",
        "0 7 b", "7 8 a", "8 13 x", "13 18 y",
    )


def test_remaining_chain_counts_indirect_followers():
    assert_plan(
        "a 5\nb 1\nc 1 b\nd 4 c\n",
        "0 1 b", "1 6 a", "6 7 c", "7 11 d",
    )


def test_priority_goes_before_the_remaining_chain():
    assert_plan("a 9\nb 1 prio=6\n", "0 1 b", "1 10 a")


def test_settings_of_followers_do_not_change_the_chain():
    assert_plan(
        "a 5\nb 1\nc 9 b prio=0 after=1h due=1\n",
        "0 1 b", "1 6 a", "60 69 c late 68",
    )


def test_chain_decides_among_jobs_needing_different_skills():
    assert_output(
        run("@worker w x y\na 1 needs=x\nb 2 needs=y\n"),
        ["0 2 b w", "2 3 a w"],
    )


def test_job_waits_for_all_its_dependencies():
    assert_plan("c 1 a b\na 2\nb 3", "0 3 b", "3 5 a", "5 6 c")


def test_repeated_dependency_changes_nothing():
    assert_plan("b 1 a a\na 2", "0 2 a", "2 3 b")


def test_spaces_and_blank_lines_are_ignored():
    assert_plan("\n   b   1   a  \n\n a 2 \r\n", "0 2 a", "2 3 b")


def test_limits_of_names_and_lengths():
    longest = "a" * 20
    assert_plan(
        f"{longest} 99999\n9-_Z 00001",
        f"0 99999 {longest}", "99999 100000 9-_Z",
    )


def test_long_chain():
    text = "".join(f"j{i} 1 j{i + 1}\n" for i in range(5000)) + "j5000 1\n"
    result = run(text)
    assert result.returncode == 0
    assert result.stdout.decode().splitlines()[-1] == "5000 5001 j0"
