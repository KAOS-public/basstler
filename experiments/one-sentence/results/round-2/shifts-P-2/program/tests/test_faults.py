import pytest
from running import assert_fault, run


@pytest.mark.parametrize("arguments, message", [
    ((), "no command"),
    (("other",), "unknown command other"),
    (("Plan",), "unknown command Plan"),
    (("other", "extra"), "unknown command other"),
    (("",), "unknown command "),
    (("plan", "extra"), "unexpected argument extra"),
    (("plan", "plan", "more"), "unexpected argument plan"),
])
def test_faulty_arguments(arguments, message):
    assert_fault(run("", *arguments), 2, message)


def test_argument_faults_go_before_text_faults():
    assert_fault(run("?\n", "other"), 2, "unknown command other")


@pytest.mark.parametrize("arguments, message", [
    (("--other",), "unknown option --other"),
    (("--",), "unknown option --"),
    (("--Workers", "1"), "unknown option --Workers"),
    (("--workers=2",), "unknown option --workers=2"),
    (("-workers", "2"), "unexpected argument -workers"),
    (("--workers", "1", "extra"), "unexpected argument extra"),
    (("--workers", "1", "--workers", "1"), "repeated option --workers"),
    (("--workers", "1", "--workers"), "repeated option --workers"),
    (("--workers", "1", "--workers", "x"), "repeated option --workers"),
    (("--workers",), "missing value for --workers"),
    (("--workers", "0"), "bad value for --workers"),
    (("--workers", "00"), "bad value for --workers"),
    (("--workers", "100"), "bad value for --workers"),
    (("--workers", "001"), "bad value for --workers"),
    (("--workers", ""), "bad value for --workers"),
    (("--workers", "+1"), "bad value for --workers"),
    (("--workers", "-1"), "bad value for --workers"),
    (("--workers", " 1"), "bad value for --workers"),
    (("--workers", "1\n"), "bad value for --workers"),
    (("--workers", "٣"), "bad value for --workers"),
    (("--workers", "--other"), "bad value for --workers"),
    (("--workers", "--workers"), "bad value for --workers"),
    # The leftmost fault is the one reported.
    (("extra", "--other"), "unexpected argument extra"),
    (("--other", "extra"), "unknown option --other"),
    (("--workers", "0", "--other"), "bad value for --workers"),
    (("--other", "--workers", "0"), "unknown option --other"),
])
def test_faulty_options(arguments, message):
    assert_fault(run("?\n", "plan", *arguments), 2, message)


@pytest.mark.parametrize("command", ["--workers", "--other"])
def test_the_command_comes_first(command):
    assert_fault(run("", command, "plan"), 2, f"unknown command {command}")


def test_text_faults_stay_with_options():
    result = run("a 1 a\n", "plan", "--workers", "2")
    assert_fault(result, 1, "cycle a a")


def test_unknown_option_that_is_not_utf8_is_quoted_as_written():
    result = run(b"", "plan", b"--a\xff")
    assert result.returncode == 2
    assert result.stderr == b"error: unknown option --a\xff\n"


@pytest.mark.parametrize("line, fault", [
    ("a.b 1", "bad name a.b"),
    ("é 1", "bad name é"),
    ("A" * 21 + " 1", "bad name " + "A" * 21),
    ("a 1 a c! d?", "bad name c!"),
    ("a", "no length"),
    ("a 0", "bad length 0"),
    ("a 00000", "bad length 00000"),
    ("a 100000", "bad length 100000"),
    ("a 000001", "bad length 000001"),
    ("a -1", "bad length -1"),
    ("a +1", "bad length +1"),
    ("a 1_0", "bad length 1_0"),
    ("a 1.5", "bad length 1.5"),
    ("a ٣", "bad length ٣"),
    ("a! x b!", "bad name a!"),
    ("a! ", "bad name a!"),
    ("a x b!", "bad length x"),
])
def test_faulty_line(line, fault):
    assert_fault(run(f"{line}\n", "plan"), 1, f"line 1: {fault}")


@pytest.mark.parametrize("line", ["a", "a x", "a 1 b!", "a 2"])
def test_duplicate_goes_before_later_faults_of_its_line(line):
    assert_fault(run(f"a 1\n{line}\n", "plan"), 1, "line 2: duplicate job a")


def test_bad_goes_before_duplicate():
    assert_fault(run("a! 1\na! 1\n", "plan"), 1, "line 1: bad name a!")


def test_blank_lines_count():
    assert_fault(run("\n  \r\na 1\r\n\nb\n", "plan"), 1,
                 "line 5: no length")


def test_first_faulty_line_is_reported():
    assert_fault(run("a 1\nb x\nc! 1\n", "plan"), 1, "line 2: bad length x")


@pytest.mark.parametrize("text, message", [
    ("a 1 nowhere\n", "line 1: unknown job nowhere"),
    ("a 1 nowhere\nb\n", "line 1: unknown job nowhere"),
    ("b\na 1 nowhere\n", "line 1: no length"),
    ("\na 1\nb 1 a A C\n", "line 3: unknown job C"),
    ("a 1 x y\n", "line 1: unknown job x"),
    ("a 1 x b!\n", "line 1: unknown job x"),
    ("a 1 b! x\n", "line 1: bad name b!"),
    ("a 0 x\n", "line 1: bad length 0"),
    ("a 1\na 1 x\n", "line 2: duplicate job a"),
])
def test_unknown_dependency(text, message):
    assert_fault(run(text, "plan"), 1, message)


@pytest.mark.parametrize("later_line, fault", [
    ("b", "no length"),
    ("b x", "bad length x"),
    ("b 1 c!", "bad name c!"),
    ("b 1 nowhere", "unknown job nowhere"),
])
def test_job_with_a_faulty_line_still_counts(later_line, fault):
    assert_fault(run(f"a 1 b\n{later_line}\n", "plan"), 1, f"line 2: {fault}")


def test_bytes_that_are_not_utf8_are_quoted_as_written():
    result = run(b"a\xff 1\n", "plan")
    assert result.returncode == 1
    assert result.stdout == b""
    assert result.stderr == b"error: line 1: bad name a\xff\n"
