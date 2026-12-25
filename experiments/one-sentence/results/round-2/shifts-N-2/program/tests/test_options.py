import pytest

from running import assert_fault, run_command


@pytest.mark.parametrize(
    "arguments, fault",
    [
        (["--workers", "2"], b"unknown command --workers"),
        (["plan", "--other"], b"unknown option --other"),
        (["plan", "--"], b"unknown option --"),
        (["plan", "--workers=2"], b"unknown option --workers=2"),
        (["plan", "--Workers", "2"], b"unknown option --Workers"),
        (["plan", b"--\xff"], b"unknown option --\xff"),
        (["plan", "--a\nb"], b"unknown option --a\\nb"),
        (["plan", "-w"], b"unexpected argument -w"),
        (["plan", "--workers", "2", "3"], b"unexpected argument 3"),
        (["plan", "--workers"], b"missing value for --workers"),
        (["plan", "--workers", "2", "--workers"],
         b"repeated option --workers"),
        (["plan", "--workers", "2", "--workers", "x"],
         b"repeated option --workers"),
        (["plan", "--workers", "x", "--workers", "2"],
         b"bad value for --workers"),
        (["plan", "--workers", "0", "more"], b"bad value for --workers"),
        (["plan", "more", "--workers", "0"], b"unexpected argument more"),
        (["plan", "--other", "--workers"], b"unknown option --other"),
        *[
            (["plan", "--workers", word], b"bad value for --workers")
            for word in [
                "", "0", "00", "100", "001", "-1", "+1", " 1", "1\n", "1.0",
                "\u0661", "--workers", "--other", b"\xff",
            ]
        ],
    ],
)
def test_option_faults(arguments, fault):
    assert_fault(run_command("!", arguments), 2, fault)


def test_text_is_checked_with_options():
    result = run_command("a", ["plan", "--workers", "2"])
    assert_fault(result, 1, b"line 1: no length")
