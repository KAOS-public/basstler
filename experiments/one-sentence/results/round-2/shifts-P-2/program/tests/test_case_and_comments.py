import pytest
from running import assert_fault, assert_plan, run


def test_example():
    assert_plan("Build 30   # the shell\npaint 20 BUILD#walls\n",
                "0 30 Build", "30 50 paint")


def test_need_on_an_earlier_or_later_line_in_any_case():
    assert_plan("Paint 2 bUILD\nBuild 3\ndry 1 PAINT\n",
                "0 3 Build", "3 5 Paint", "5 6 dry")


def test_need_repeated_in_another_case_changes_nothing():
    assert_plan("b 1 a A\nA 1\n", "0 1 A", "1 2 b")


@pytest.mark.parametrize("first, second", [
    ("Build", "build"), ("build", "BUILD"), ("a-B_1", "A-b_1"),
])
def test_duplicate_is_quoted_as_written_there(first, second):
    assert_fault(run(f"{first} 1\n{second} 1\n", "plan"), 1,
                 f"line 2: duplicate job {second}")


def test_unknown_job_is_quoted_as_written_there():
    assert_fault(run("a 1 NoWhere\n", "plan"), 1,
                 "line 1: unknown job NoWhere")


@pytest.mark.parametrize("text, cycle", [
    ("Ab 1 AB\n", "Ab Ab"),
    ("Alpha 1 BETA\nBeta 1 alpha\n", "Alpha Beta Alpha"),
    # The repeated need counts where it is first written.
    ("a 1 C b c\nB 1 A\nc 1 A\n", "a c a"),
])
def test_cycle_uses_the_spelling_of_each_own_line(text, cycle):
    assert_fault(run(text, "plan"), 1, f"cycle {cycle}")


@pytest.mark.parametrize("arguments, message", [
    (("PLAN",), "unknown command PLAN"),
    (("plan", "--WORKERS", "1"), "unknown option --WORKERS"),
])
def test_commands_and_options_keep_their_case(arguments, message):
    assert_fault(run("", *arguments), 2, message)


def test_word_that_only_lowers_to_a_name_is_not_that_name():
    kelvin = "\u212a"
    result = run(f"a 1 k\n{kelvin} 1\n".encode(), "plan")
    assert result.returncode == 1
    assert result.stderr == b"error: line 1: unknown job k\n"


@pytest.mark.parametrize("text", ["#", "# a 1\n", "  #x\n\n\t## y # z\r\n"])
def test_only_comments_print_nothing(text):
    assert_plan(text)


def test_comment_directly_after_any_word():
    # b needs nothing, as its "a" is part of the comment.
    assert_plan("a 2#x\nb 1#a\nc 1 a# nowhere!\n",
                "0 2 a", "2 3 b", "3 4 c")


@pytest.mark.parametrize("line, fault", [
    ("a#1", "no length"),
    ("a # 1", "no length"),
    ("a 0#1", "bad length 0"),
    ("a! 1 # fine", "bad name a!"),
    ("a 1 x#y", "unknown job x"),
])
def test_fault_before_a_comment(line, fault):
    assert_fault(run(f"{line}\n", "plan"), 1, f"line 1: {fault}")


def test_comment_lines_are_counted():
    assert_fault(run("# one\n\n  # three\nb\n", "plan"), 1,
                 "line 4: no length")


def test_name_in_a_comment_is_no_job():
    assert_fault(run("a 1 b\n# b 1\n", "plan"), 1, "line 1: unknown job b")


def test_comment_that_is_not_utf8_is_ignored():
    result = run(b"a 1 # \xff\n", "plan")
    assert (result.returncode, result.stdout) == (0, b"0 1 a\n")
