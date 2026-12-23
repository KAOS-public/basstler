import subprocess
import sys

import pytest

from test_plan import MAIN, run


def assert_fault(result, code, fault):
    assert result.returncode == code
    assert result.stdout == ""
    assert result.stderr == f"error: {fault}\n"


@pytest.mark.parametrize(
    "arguments, fault",
    [
        ([], "no command"),
        (["other"], "unknown command other"),
        (["Plan"], "unknown command Plan"),
        (["other", "plan"], "unknown command other"),
        (["two words"], "unknown command two words"),
        (["plan", "extra"], "unexpected argument extra"),
        (["plan", "plan", "more"], "unexpected argument plan"),
    ],
)
def test_faulty_arguments(arguments, fault):
    assert_fault(run("a 1\n", *arguments), 2, fault)


def test_faulty_arguments_go_before_faulty_text():
    assert_fault(run("? ?\n", "other"), 2, "unknown command other")


@pytest.mark.parametrize(
    "text, fault",
    [
        ("a.b 1", "line 1: bad name a.b"),
        ("é 1", "line 1: bad name é"),
        ("A" * 21 + " 1", "line 1: bad name " + "A" * 21),
        ("a 1 b c! d?\nb 1", "line 1: bad name c!"),
        ("a 1 b c! d?", "line 1: unknown job b"),
        ("a", "line 1: no length"),
        ("a 0", "line 1: bad length 0"),
        ("a 00000", "line 1: bad length 00000"),
        ("a 100000", "line 1: bad length 100000"),
        ("a 000001", "line 1: bad length 000001"),
        ("a -1", "line 1: bad length -1"),
        ("a +1", "line 1: bad length +1"),
        ("a 1_0", "line 1: bad length 1_0"),
        ("a ١", "line 1: bad length ١"),
        ("a b", "line 1: bad length b"),
        ("a 1\na 2", "line 2: duplicate job a"),
        ("a 1\na", "line 2: duplicate job a"),
        ("a 1\na x b!", "line 2: duplicate job a"),
        ("a! x b!", "line 1: bad name a!"),
        ("a!", "line 1: bad name a!"),
        ("a x b!", "line 1: bad length x"),
        ("\n  \na 1\n\nb", "line 5: no length"),
        ("a 1\r\n\r\nb\r\n", "line 3: no length"),
        ("a 1\f\nb", "line 2: no length"),
        ("a 1\nb\nc! 1", "line 2: no length"),
        # Lines of workers, see also test_named_workers.py.
        ("@", "line 1: unknown directive @"),
        ("@Worker a", "line 1: unknown directive @Worker"),
        ("@workers", "line 1: unknown directive @workers"),
        ("@workerAnna", "line 1: unknown directive @workerAnna"),
        ("@job a.b c", "line 1: unknown directive @job"),
        ("@worker", "line 1: no name"),
        ("@worker # Anna", "line 1: no name"),
        ("@worker a.b c", "line 1: bad name a.b"),
        ("@worker @worker", "line 1: bad name @worker"),
        ("@worker " + "a" * 21, "line 1: bad name " + "a" * 21),
        ("@worker a\n@worker A b", "line 2: duplicate worker A"),
        ("@worker a b c.d e!", "line 1: bad name c.d"),
        ("a\n@worker", "line 1: no length"),
        ("@worker\na", "line 1: no name"),
        ("a 1 b\n@worker b", "line 1: unknown job b"),
        ("a 1 @worker\n@worker b", "line 1: bad name @worker"),
    ],
)
def test_faulty_text(text, fault):
    assert_fault(run(text, "plan"), 1, fault)


def test_bytes_that_are_not_utf_8_are_quoted_as_written():
    result = subprocess.run(
        [sys.executable, str(MAIN), "plan"],
        input=b"a\xff 1\n",
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 1
    assert result.stdout == b""
    assert result.stderr == b"error: line 1: bad name a\xff\n"


@pytest.mark.parametrize(
    "text, fault",
    [
        ("a 1 b", "line 1: unknown job b"),
        ("a 1 B", "line 1: unknown job B"),
        ("a 1 x y", "line 1: unknown job x"),
        ("a 1\nb 1 a x", "line 2: unknown job x"),
        ("a 1 x\nb", "line 1: unknown job x"),
        ("a\nb 1 x", "line 1: no length"),
        ("a 1 b\nb", "line 2: no length"),
        ("a 1 b\nb x", "line 2: bad length x"),
        ("a 1 b\nb 1 c!", "line 2: bad name c!"),
        ("a 1\na 1 x", "line 2: duplicate job a"),
        ("a x y", "line 1: bad length x"),
        ("a 1 x b!", "line 1: unknown job x"),
        ("a 1 b! x", "line 1: bad name b!"),
        ("a 1 a\nb 1 x", "line 2: unknown job x"),
        ("a 1 a\nb", "line 2: no length"),
    ],
)
def test_unknown_jobs_and_the_order_of_faults(text, fault):
    assert_fault(run(text, "plan"), 1, fault)


@pytest.mark.parametrize(
    "text, cycle",
    [
        ("a 5 b\nb 5 c a\nc 5 a", "a b a"),
        ("a 1 a", "a a"),
        ("a 1 b a\nb 1 a", "a a"),
        ("a 1\nb 1 a b", "b b"),
        # The first job depends on a cycle but is not on one.
        ("x 1 b\nb 1 c\nc 1 b", "b c b"),
        # The first job is depended on by a cycle but is not on one.
        ("x 1\nb 1 x c\nc 1 b", "b c b"),
        # The first job in the text, not the first cycle found.
        ("x 1 c\na 1 b\nb 1 a\nc 1 d\nd 1 c", "a b a"),
        # The shortest goes before the leftmost.
        ("a 1 b d\nb 1 c\nc 1 a\nd 1 a", "a d a"),
        # Equally short: the one written further left.
        ("a 1 c b\nb 1 a\nc 1 a", "a c a"),
        # The first difference decides, not a later one.
        ("a 1 b c\nb 1 e d\nc 1 d\nd 1 a\ne 1 a", "a b e a"),
        # A repeated dependency stands where it is written first.
        ("a 1 b c b\nb 1 a\nc 1 a", "a b a"),
    ],
)
def test_cycles(text, cycle):
    assert_fault(run(text, "plan"), 1, f"cycle {cycle}")


def test_very_long_cycle_behind_a_very_long_chain():
    count = 20000
    lines = [f"c{i} 1 c{i + 1}" for i in range(count)]
    lines.append(f"c{count} 1 r0")
    lines += [f"r{i} 1 r{(i + 1) % count}" for i in range(count)]
    names = [f"r{i}" for i in range(count)] + ["r0"]
    assert_fault(run("\n".join(lines), "plan"), 1, "cycle " + " ".join(names))
