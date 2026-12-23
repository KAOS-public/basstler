import pytest
from test_faults import run

from faults import ArgumentFault
from options import Options, read_options


@pytest.mark.parametrize(
    "word, workers",
    [("1", 1), ("01", 1), ("9", 9), ("10", 10), ("99", 99)],
)
def test_reads_the_number_of_workers(word, workers):
    assert read_options(["--workers", word]) == Options(workers=workers)


def test_no_option_is_given_by_default():
    assert read_options([]) == Options(workers=None)


@pytest.mark.parametrize(
    "word",
    ["0", "00", "100", "001", "-1", "+1", "1.0", " 1", "1\n", "١", "", "x"]
    + ["--workers", "--other"],
)
def test_refuses_a_bad_number_of_workers(word):
    with pytest.raises(ArgumentFault, match="^bad value for --workers$"):
        read_options(["--workers", word])


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["--other"], "unknown option --other"),
        (["--"], "unknown option --"),
        (["--workers=2"], "unknown option --workers=2"),
        (["--Workers", "2"], "unknown option --Workers"),
        (["--workers"], "missing value for --workers"),
        (["--workers", "1", "--workers", "2"], "repeated option --workers"),
        (["--workers", "1", "--workers"], "repeated option --workers"),
        (["--workers", "1", "--workers", "x"], "repeated option --workers"),
        # The leftmost faulty argument is reported.
        (["--workers", "0", "--other"], "bad value for --workers"),
        (["--workers", "0", "--workers"], "bad value for --workers"),
        (["--other", "--workers"], "unknown option --other"),
        (["extra", "--other"], "unexpected argument extra"),
        (["--other", "extra"], "unknown option --other"),
        (["--workers", "2", "3"], "unexpected argument 3"),
        (["-workers", "2"], "unexpected argument -workers"),
    ],
)
def test_reports_the_leftmost_faulty_argument(arguments, message):
    with pytest.raises(ArgumentFault) as caught:
        read_options(arguments)
    assert str(caught.value) == message


@pytest.mark.parametrize(
    "arguments, line",
    [
        (["plan", "--workers", "0"], b"error: bad value for --workers\n"),
        (["plan", "--workers"], b"error: missing value for --workers\n"),
        (["plan", "--a\nb"], b"error: unknown option --a\\nb\n"),
        (["plan", b"--\xff"], b"error: unknown option --\xff\n"),
        (["--workers", "2", "plan"], b"error: unknown command --workers\n"),
    ],
)
def test_option_faults_go_before_text_faults(arguments, line):
    assert run(b"?\n", *arguments) == (2, b"", line)


@pytest.mark.parametrize(
    "arguments, output",
    [
        ([], b"0 3 a\n3 5 b\n"),
        (["--workers", "1"], b"0 3 a 1\n3 5 b 1\n"),
        (["--workers", "02"], b"0 3 a 1\n0 2 b 2\n"),
    ],
)
def test_worker_numbers_are_printed_if_the_option_is_given(arguments, output):
    assert run(b"a 3\nb 2\n", "plan", *arguments) == (0, output, b"")


def test_text_is_checked_the_same_with_the_option():
    assert run(b"a\n", "plan", "--workers", "2") == (
        1,
        b"",
        b"error: line 1: no length\n",
    )
