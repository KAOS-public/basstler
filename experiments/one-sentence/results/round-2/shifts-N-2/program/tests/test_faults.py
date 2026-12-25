import pytest

from running import assert_fault, run_command


@pytest.mark.parametrize(
    "arguments, fault",
    [
        ([], b"no command"),
        (["other"], b"unknown command other"),
        (["other", "more"], b"unknown command other"),
        ([""], b"unknown command "),
        (["Plan"], b"unknown command Plan"),
        (["plan", "more", "still"], b"unexpected argument more"),
        (["plan", "plan"], b"unexpected argument plan"),
        (["two words"], b"unknown command two words"),
        ([b"\xff"], b"unknown command \xff"),
        (["a\nb"], b"unknown command a\\nb"),
    ],
)
def test_argument_faults_go_before_text_faults(arguments, fault):
    assert_fault(run_command("!", arguments), 2, fault)


@pytest.mark.parametrize(
    "text, fault",
    [
        ("a", "line 1: no length"),
        ("a 0", "line 1: bad length 0"),
        ("a 100000", "line 1: bad length 100000"),
        ("a 000001", "line 1: bad length 000001"),
        ("a -1", "line 1: bad length -1"),
        ("a 1.5", "line 1: bad length 1.5"),
        ("a \u00b9", "line 1: bad length \u00b9"),
        ("-a 1", "line 1: bad name -a"),
        ("_a 1", "line 1: bad name _a"),
        ("\u00e9 1", "line 1: bad name \u00e9"),
        ("a" * 21 + " 1", "line 1: bad name " + "a" * 21),
        ("a\t1", "line 1: bad name a\t1"),
        ("a 1\t", "line 1: bad length 1\t"),
        ("\t", "line 1: bad name \t"),
        ("a 1 b!", "line 1: bad name b!"),
        ("a! 0 c!", "line 1: bad name a!"),
        ("a! ", "line 1: bad name a!"),
        ("a 0 c!", "line 1: bad length 0"),
        ("a 1 b! c!", "line 1: bad name b!"),
        ("a 1\na 2", "line 2: duplicate job a"),
        ("a 1\na", "line 2: duplicate job a"),
        ("a 1\na 0 !", "line 2: duplicate job a"),
        ("\n\r\n  \na", "line 4: no length"),
        ("a 1\r\nb x\r\n", "line 2: bad length x"),
        ("a 1\rb 2", "line 1: bad length 1\rb"),
        ("a x\nb!", "line 1: bad length x"),
        ("a 1 missing\nb", "line 1: unknown job missing"),
        ("a 1 a\nb", "line 2: no length"),
        ("a 1 missing", "line 1: unknown job missing"),
        ("a 1\nb 1 a x y", "line 2: unknown job x"),
        ("a 1 x\nb", "line 1: unknown job x"),
        ("a 1 x b!", "line 1: unknown job x"),
        ("a 1 b! x", "line 1: bad name b!"),
        ("a 0 x", "line 1: bad length 0"),
        ("a 1\na 1 x", "line 2: duplicate job a"),
        ("a 1 a\nb 1 x", "line 2: unknown job x"),
    ],
)
def test_text_faults(text, fault):
    assert_fault(run_command(text, ["plan"]), 1, fault.encode())


@pytest.mark.parametrize(
    "text, fault",
    [
        (b"\xff 1", b"line 1: bad name \xff"),
        (b"a 1\nb \xff", b"line 2: bad length \xff"),
        (b"a\n\xff 1", b"line 1: no length"),
    ],
)
def test_undecodable_bytes_are_quoted_as_written(text, fault):
    assert_fault(run_command(text, ["plan"]), 1, fault)
