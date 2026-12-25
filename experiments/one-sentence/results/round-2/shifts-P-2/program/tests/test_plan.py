import pytest
from running import assert_plan


def test_example_with_a_dependency_on_a_later_line():
    assert_plan("paint 20 build\nbuild 30\n", "0 30 build", "30 50 paint")


@pytest.mark.parametrize("text", ["", "\n", "   \n\n  \n"])
def test_empty_text_prints_nothing(text):
    assert_plan(text)


def test_equal_independent_jobs_keep_the_order_of_the_text():
    assert_plan("b 2\na 2\nc 2", "0 2 b", "2 4 a", "4 6 c")


def test_freed_job_goes_before_later_lines():
    assert_plan("x 1 y\ny 1\nz 1\n", "0 1 y", "1 2 x", "2 3 z")


def test_job_waits_for_all_dependencies():
    assert_plan("c 1 a b\na 2\nd 4\nb 3\n",
                "0 4 d", "4 7 b", "7 9 a", "9 10 c")


def test_dependency_named_twice_changes_nothing():
    assert_plan("b 1 a a\na 1\n", "0 1 a", "1 2 b")


def test_blank_lines_and_extra_spaces_are_ignored():
    assert_plan("\n   b   5   a   \n\n  a  007  \r\n   \n",
                "0 7 a", "7 12 b")


def test_names_and_lengths_at_their_limits():
    long_name = "A" * 20
    assert_plan(f"{long_name} 99999\n9_-z 00001 {long_name}\n",
                f"0 99999 {long_name}", "99999 100000 9_-z")


def test_long_chain_written_backwards():
    count = 20000
    text = "".join(f"j{i} 1 j{i + 1}\n" for i in range(count - 1))
    text += f"j{count - 1} 1\n"
    lines = [f"{t} {t + 1} j{count - 1 - t}" for t in range(count)]
    assert_plan(text, *lines)
