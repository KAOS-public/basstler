import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(text, *arguments):
    return subprocess.run(
        [sys.executable, str(MAIN), *(arguments or ["plan"])],
        input=text, capture_output=True, text=True, timeout=60,
    )


@pytest.mark.parametrize("text, expected", [
    ("paint 20 build\nbuild 30\n", "0 30 build\n30 50 paint\n"),
    ("", ""),
    ("\n   \n\n", ""),
    ("  a   5  \n\n  b 00007   a  ", "0 5 a\n5 12 b\n"),
    ("a 1 b b\nb 2\n", "0 2 b\n2 3 a\n"),
    # A job that became ready goes before one ready longer, by chain or text.
    ("a 1 b\nb 1\nc 1\n", "0 1 b\n1 2 a\n2 3 c\n"),
    ("d 1 b c\nc 2 a\nb 3 a\na 4\n", "0 4 a\n4 7 b\n7 9 c\n9 10 d\n"),
    ("A_-9 99999\n1234567890abcdefghij 1\n",
     "0 99999 A_-9\n99999 100000 1234567890abcdefghij\n"),
])
def test_plan(text, expected):
    result = run(text)
    assert (result.returncode, result.stdout, result.stderr) == (0, expected, "")


def test_long_chain():
    text = "".join(f"j{i} 1 j{i + 1}\n" for i in range(5000)) + "j5000 1\n"
    lines = run(text).stdout.splitlines()
    assert (lines[0], lines[-1]) == ("0 1 j5000", "5000 5001 j0")


@pytest.mark.parametrize("text, fault", [
    ("a\n", "line 1: no length"),
    ("a 0\n", "line 1: bad length 0"),
    ("a 100000\n", "line 1: bad length 100000"),
    ("a 000001\n", "line 1: bad length 000001"),
    ("a -1\n", "line 1: bad length -1"),
    ("a x\n", "line 1: bad length x"),
    ("_a 1\n", "line 1: bad name _a"),
    ("-a 1\n", "line 1: bad name -a"),
    ("é 1\n", "line 1: bad name é"),
    ("abcdefghijklmnopqrstu 1\n", "line 1: bad name abcdefghijklmnopqrstu"),
    ("a\t1\n", "line 1: bad name a\t1"),
    ("a 1 b!\n", "line 1: bad name b!"),
    ("a 1\na 2\n", "line 2: duplicate job a"),
    # Blank lines count.
    ("\n  \na x\n", "line 3: bad length x"),
    # The first faulty line, then the leftmost faulty word.
    ("a 1\nb x\nc! 1\n", "line 2: bad length x"),
    ("a! x b!\n", "line 1: bad name a!"),
    ("a x b!\n", "line 1: bad length x"),
    ("a 1 a c! d!\n", "line 1: bad name c!"),
    ("a 1\na x b!\n", "line 2: duplicate job a"),
    # A missing word stands after all others.
    ("a!\n", "line 1: bad name a!"),
    ("a 1\na\n", "line 2: duplicate job a"),
    # Faults of no line wait until every line is sound.
    ("a 1 a\nb\n", "line 2: no length"),
    # An unknown job is a fault of its line.
    ("a 1 missing\n", "line 1: unknown job missing"),
    ("\na 1 missing\nb x\n", "line 2: unknown job missing"),
    ("a 1\nb x\nc 1 missing\n", "line 2: bad length x"),
    ("a 1 y z\n", "line 1: unknown job y"),
    ("a 1 y b!\n", "line 1: unknown job y"),
    ("a 1 b! y\n", "line 1: bad name b!"),
    ("a x y\n", "line 1: bad length x"),
    ("a 1\na 1 y\n", "line 2: duplicate job a"),
    ("a 1 a y\n", "line 1: unknown job y"),
    # Jobs with faulty lines count as jobs.
    ("a 1 b\nb\n", "line 2: no length"),
    ("a 1 b\nb x\n", "line 2: bad length x"),
    ("a 1 b\nb 1\nb 1\n", "line 3: duplicate job b"),
    # A bad name stays a bad name, though a line starts with it.
    ("a 1 b!\nb! 1\n", "line 1: bad name b!"),
    # Cycles.
    ("a 5 b\nb 5 c a\nc 5 a\n", "cycle a b a"),
    ("a 1 a\n", "cycle a a"),
    ("c 1\na 1 b\nb 1 a\n", "cycle a b a"),
    # Jobs that only wait for a cycle, or are waited for, are not on it.
    ("x 1 a\na 1 y b\nb 1 a\ny 1\n", "cycle a b a"),
    # The first job in the text, not the first cycle reached from the top.
    ("x 1 c\na 1 b\nb 1 a\nc 1 c\n", "cycle a b a"),
    # A job between two cycles is on none.
    ("m 1 c\na 1 a m\nc 1 c\n", "cycle a a"),
    ("b 1 c\nm 1 a\nc 1 b\na 1 a\n", "cycle b c b"),
    # The shortest, even if a longer one starts further left.
    ("a 1 b c\nb 1 d\nc 1 a\nd 1 a\n", "cycle a c a"),
    ("a 1 b a\nb 1 a\n", "cycle a a"),
    # Equally short: leftmost at the first place where they differ.
    ("a 1 c b\nb 1 a\nc 1 a\n", "cycle a c a"),
    ("a 1 b c\nb 1 e d\nc 1 d\nd 1 a\ne 1 a\n", "cycle a b e a"),
    ("a 1 b c b\nb 1 a\nc 1 a\n", "cycle a b a"),
])
def test_faulty_text(text, fault):
    result = run(text)
    assert (result.returncode, result.stdout, result.stderr) == (
        1, "", f"error: {fault}\n")


def test_long_cycle():
    names = [f"j{i}" for i in range(20000)]
    text = "".join(f"{a} 1 {b}\n" for a, b in zip(names, names[1:] + names[:1]))
    result = run(text)
    cycle = " ".join(names + names[:1])
    assert (result.returncode, result.stdout, result.stderr) == (
        1, "", f"error: cycle {cycle}\n")


@pytest.mark.parametrize("arguments, fault", [
    ([], "no command"),
    (["other"], "unknown command other"),
    (["other", "extra"], "unknown command other"),
    ([""], "unknown command "),
    (["plan", "extra"], "unexpected argument extra"),
    (["plan", "plan", "more"], "unexpected argument plan"),
    (["two words"], "unknown command two words"),
    (["two\nlines"], "unknown command two\\nlines"),
])
def test_faulty_arguments(arguments, fault):
    # The faulty text shows that faults in the arguments go first.
    result = subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input="a\n", capture_output=True, text=True, timeout=60,
    )
    assert (result.returncode, result.stdout, result.stderr) == (
        2, "", f"error: {fault}\n")


@pytest.mark.parametrize("text, fault", [
    (b"a\xff 1\n", b"line 1: bad name a\xff"),
    (b"a 1\r\n", b"line 1: bad length 1\r"),
])
def test_words_are_quoted_byte_for_byte(text, fault):
    result = subprocess.run(
        [sys.executable, str(MAIN), "plan"],
        input=text, capture_output=True, timeout=60,
    )
    assert (result.returncode, result.stdout, result.stderr) == (
        1, b"", b"error: " + fault + b"\n")


def outcome(text, *arguments):
    result = run(text, *arguments)
    return result.returncode, result.stdout, result.stderr


@pytest.mark.parametrize("text, workers, expected", [
    ("build 30\n", "1", "0 30 build 1\n"),
    ("build 30\n", "01", "0 30 build 1\n"),
    ("", "3", ""),
    ("a 2\nb 1\nc 1\n", "2", "0 2 a 1\n0 1 b 2\n1 2 c 2\n"),
    ("a 1\nb 1\n", "99", "0 1 a 1\n0 1 b 2\n"),
    # Both jobs ending at 2 finish first; then the first in the text starts
    # on the lowest worker, though that one did not end first.
    ("a 2\nb 1\nc 1 b\nx 1 a c\ny 1 a c\n", "2",
     "0 2 a 1\n0 1 b 2\n1 2 c 2\n2 3 x 1\n2 3 y 2\n"),
    # Worker 2 ends before worker 1, and the job waiting for both comes first.
    ("z 1 a\na 3 prio=6\nb 2 prio=6\nc 5\n", "2",
     "0 3 a 1\n0 2 b 2\n2 7 c 2\n3 4 z 1\n"),
    # A worker stays idle until a job can start.
    ("a 2\nb 1 a\nc 1 a\n", "3", "0 2 a 1\n2 3 b 1\n2 3 c 2\n"),
])
def test_plan_with_workers(text, workers, expected):
    assert outcome(text, "plan", "--workers", workers) == (0, expected, "")


def test_many_workers_all_busy():
    text = "".join(f"j{i} 1\n" for i in range(100))
    lines = run(text, "plan", "--workers", "99").stdout.splitlines()
    assert (lines[0], lines[98], lines[99]) == (
        "0 1 j0 1", "0 1 j98 99", "1 2 j99 1")


def test_cycle_with_workers():
    assert outcome("a 1 a\n", "plan", "--workers", "2") == (
        1, "", "error: cycle a a\n")


@pytest.mark.parametrize("arguments, fault", [
    (["--other"], "unknown option --other"),
    (["--"], "unknown option --"),
    (["--workers=2"], "unknown option --workers=2"),
    (["--workers"], "missing value for --workers"),
    (["--workers", "0"], "bad value for --workers"),
    (["--workers", "00"], "bad value for --workers"),
    (["--workers", "100"], "bad value for --workers"),
    (["--workers", "001"], "bad value for --workers"),
    (["--workers", "-1"], "bad value for --workers"),
    (["--workers", "+1"], "bad value for --workers"),
    (["--workers", " 1"], "bad value for --workers"),
    (["--workers", "1\n"], "bad value for --workers"),
    (["--workers", "\u0661"], "bad value for --workers"),
    (["--workers", ""], "bad value for --workers"),
    (["--workers", "--other"], "bad value for --workers"),
    (["--workers", "2", "--workers"], "repeated option --workers"),
    (["--workers", "2", "--workers", "x"], "repeated option --workers"),
    (["--workers", "2", "3"], "unexpected argument 3"),
    # The leftmost fault goes first.
    (["--workers", "x", "--other"], "bad value for --workers"),
    (["--other", "--workers", "x"], "unknown option --other"),
    (["extra", "--other"], "unexpected argument extra"),
    (["--other", "extra"], "unknown option --other"),
])
def test_faulty_options(arguments, fault):
    assert outcome("a\n", "plan", *arguments) == (2, "", f"error: {fault}\n")


def test_option_before_command():
    assert outcome("a\n", "--workers", "2", "plan") == (
        2, "", "error: unknown command --workers\n")


@pytest.mark.parametrize("text, expected", [
    ("Build 30   # the shell\npaint 20 BUILD#walls\n", "0 30 Build\n30 50 paint\n"),
    # The job's own line spells it, also if it stands further down.
    ("paint 20 BUILD build\nbUiLd 30\n", "0 30 bUiLd\n30 50 paint\n"),
    ("# only a comment\n   # another\n#\n", ""),
    ("a 1 # b x ! # more\n", "0 1 a\n"),
    ("a 1#\nb 2 A#a\n", "0 1 a\n1 3 b\n"),
])
def test_case_and_comments(text, expected):
    assert outcome(text, "plan") == (0, expected, "")


@pytest.mark.parametrize("text, fault", [
    ("Build 1\nbuild 2\n", "line 2: duplicate job build"),
    ("build 1\nBUILD x\n", "line 2: duplicate job BUILD"),
    ("a 1 Missing\n", "line 1: unknown job Missing"),
    ("a XY\n", "line 1: bad length XY"),
    # Cycles spell each name as its job's line does.
    ("Ab 1 CD\ncD 1 aB\n", "cycle Ab cD Ab"),
    ("Ab 1 AB\n", "cycle Ab Ab"),
    # Comment lines count.
    ("# one\n\n  # three\na x # four\n", "line 4: bad length x"),
    ("a# 1\n", "line 1: no length"),
    ("a 1 b#\nb#\n", "line 2: no length"),
    ("a 1 b\n# b 1\n", "line 1: unknown job b"),
    # The Kelvin sign is no k, though it lowers to one.
    ("a 1 k\n\u212a 1\n", "line 1: unknown job k"),
])
def test_faults_with_case_and_comments(text, fault):
    assert outcome(text, "plan") == (1, "", f"error: {fault}\n")


def test_comment_may_hold_any_bytes():
    result = subprocess.run(
        [sys.executable, str(MAIN), "plan"],
        input=b"a 1 #\xff\t\r\n", capture_output=True, timeout=60,
    )
    assert (result.returncode, result.stdout, result.stderr) == (0, b"0 1 a\n", b"")


@pytest.mark.parametrize("arguments, fault", [
    (["Plan"], "unknown command Plan"),
    (["plan", "--Workers", "2"], "unknown option --Workers"),
])
def test_commands_and_options_keep_their_case(arguments, fault):
    assert outcome("", *arguments) == (2, "", f"error: {fault}\n")


@pytest.mark.parametrize("text, expected", [
    ("sweep 10\nbuild 30 prio=8\n", "0 30 build\n30 40 sweep\n"),
    # Without the setting a job has 5.
    ("a 1 prio=4\nb 1\nc 1 prio=6\n", "0 1 c\n1 2 b\n2 3 a\n"),
    ("a 1 prio=0\nb 1 prio=9\n", "0 1 b\n1 2 a\n"),
    # Among equal priorities and chains, the order of the text.
    ("a 1 prio=5\nb 1\nc 1 prio=5\n", "0 1 a\n1 2 b\n2 3 c\n"),
    # A high priority does not let a job start before its dependencies.
    ("a 1 b prio=9\nb 1 prio=0\nc 1\n", "0 1 c\n1 2 b\n2 3 a\n"),
    # A job that becomes ready goes before ones ready longer.
    ("a 1\nb 1\nc 1 a prio=7\n", "0 1 a\n1 2 c\n2 3 b\n"),
    # Settings before, between and after the dependencies.
    ("a 1\nb 1\nc 1 prio=9 a b\n", "0 1 a\n1 2 b\n2 3 c\n"),
    ("a 1\nb 1\nc 1 a prio=9 b\nd 1\n", "0 1 a\n1 2 b\n2 3 c\n3 4 d\n"),
    ("a 1 prio=1#prio=x\nb 1\n", "0 1 b\n1 2 a\n"),
])
def test_priority(text, expected):
    assert outcome(text, "plan") == (0, expected, "")


def test_priority_with_workers():
    assert outcome("a 2\nb 2\nc 2 prio=8\n", "plan", "--workers", "2") == (
        0, "0 2 c 1\n0 2 a 2\n2 4 b 1\n", "")


@pytest.mark.parametrize("text, fault", [
    ("a 1 size=2\n", "line 1: unknown setting size=2"),
    ("a 1 Prio=2\n", "line 1: unknown setting Prio=2"),
    ("a 1 PRIO=2\n", "line 1: unknown setting PRIO=2"),
    ("a 1 =\n", "line 1: unknown setting ="),
    ("a 1 =2\n", "line 1: unknown setting =2"),
    ("a 1 b!=2\n", "line 1: unknown setting b!=2"),
    ("a 1 prio=2 prio=2\n", "line 1: repeated setting prio=2"),
    ("a 1 prio=2 a prio=x\n", "line 1: repeated setting prio=x"),
    ("a 1 prio=\n", "line 1: bad setting prio="),
    ("a 1 prio=10\n", "line 1: bad setting prio=10"),
    ("a 1 prio=05\n", "line 1: bad setting prio=05"),
    ("a 1 prio=-1\n", "line 1: bad setting prio=-1"),
    ("a 1 prio=x\n", "line 1: bad setting prio=x"),
    ("a 1 prio=\u0661\n", "line 1: bad setting prio=\u0661"),
    ("a 1 prio=1=2\n", "line 1: bad setting prio=1=2"),
    ("a 1 prio=x prio=1\n", "line 1: bad setting prio=x"),
    # The leftmost fault goes first.
    ("a 1 y prio=x\n", "line 1: unknown job y"),
    ("a 1 prio=x y\n", "line 1: bad setting prio=x"),
    ("a x prio=x\n", "line 1: bad length x"),
    # Before the end of the length, a = is no setting.
    ("a=1 1\n", "line 1: bad name a=1"),
    ("a prio=1\n", "line 1: bad length prio=1"),
])
def test_faulty_settings(text, fault):
    assert outcome(text, "plan") == (1, "", f"error: {fault}\n")


@pytest.mark.parametrize("word, minutes", [
    ("450", 450),
    ("450m", 450),
    ("7h", 420),
    ("7h30m", 450),
    ("0h1m", 1),
    ("1h0m", 60),
    ("1h59m", 119),
    ("00001h00059m", 119),
    ("99999m", 99999),
    ("1666h", 99960),
    ("1666h39m", 99999),
])
def test_length_forms(word, minutes):
    assert outcome(f"a {word}\n", "plan") == (0, f"0 {minutes} a\n", "")


def test_hours_and_minutes_show_as_minutes():
    assert outcome("build 1h30m\npaint 45m build\n", "plan") == (
        0, "0 90 build\n90 135 paint\n", "")


@pytest.mark.parametrize("word", [
    "7h30", "1.5h", "30m7h", "1h60m", "1h00060m",
    "1667h", "1666h40m", "0h0m", "0h", "0m",
    "100000m", "000001h", "1h000001m",
    "h", "m", "h30m", "7hm", "7H", "7M", "7h30M", "7s", "7mm", "7h7h",
    "-1h", "+1m", "\u0661h",
])
def test_bad_length_forms(word):
    assert outcome(f"a {word}\n", "plan") == (
        1, "", f"error: line 1: bad length {word}\n")


EXAMPLE = "paint 20 after=1h prio=9\nbuild 50\nsweep 30\nclean 5 paint\n"


@pytest.mark.parametrize("text, expected", [
    (EXAMPLE, "0 50 build\n50 80 sweep\n80 100 paint\n100 105 clean\n"),
    (EXAMPLE.replace("sweep 30\n", ""),
     "0 50 build\n60 80 paint\n80 85 clean\n"),
    # A job may start exactly at its time, and then its priority counts.
    ("a 10\nb 1\nc 1 after=10 prio=9\n", "0 10 a\n10 11 c\n11 12 b\n"),
    # Nothing can start at first.
    ("a 1 after=7\n", "7 8 a\n"),
    # The earliest of the times comes first, not the first in the text.
    ("a 1 after=20\nb 1 after=10\n", "10 11 b\n20 21 a\n"),
    # No worker holds back for a more urgent job that is not yet possible.
    ("a 100\nb 1 after=1 prio=9\n", "0 100 a\n100 101 b\n"),
    # Both the time and the dependencies must allow the start.
    ("a 10\nb 1 a after=5\n", "0 10 a\n10 11 b\n"),
    ("a 10\nb 1 a after=15\n", "0 10 a\n15 16 b\n"),
    ("a 1 after=0\n", "0 1 a\n"),
    ("a 1 after=0h\n", "0 1 a\n"),
    ("a 1 after=45m\n", "45 46 a\n"),
    ("a 1 after=1h30m\n", "90 91 a\n"),
    ("a 1 after=99999\n", "99999 100000 a\n"),
])
def test_earliest_start(text, expected):
    assert outcome(text, "plan") == (0, expected, "")


@pytest.mark.parametrize("text, expected", [
    # A free worker takes a job whose time comes while another is busy.
    ("a 10\nb 2 after=3\n", "0 10 a 1\n3 5 b 2\n"),
    # The time comes while all workers are busy.
    ("a 10\nb 10\nc 1 after=3\n", "0 10 a 1\n0 10 b 2\n10 11 c 1\n"),
    # Jobs released together go to the workers by priority.
    ("a 1 after=5\nb 1 after=5 prio=9\n", "5 6 b 1\n5 6 a 2\n"),
    # A job ends and another is released at the same time.
    ("a 5\nb 1 after=5 prio=9\nc 1 a\n", "0 5 a 1\n5 6 b 1\n5 6 c 2\n"),
])
def test_earliest_start_with_workers(text, expected):
    assert outcome(text, "plan", "--workers", "2") == (0, expected, "")


def test_summary_counts_waiting_as_idle():
    assert outcome("a 5 after=10\n", "summary") == (
        0, "jobs 1\nend 15\nwork 5\nworker 1 busy 5 idle 10\nlate 0\n", "")


@pytest.mark.parametrize("text, fault", [
    ("a 1 after=\n", "line 1: bad setting after="),
    ("a 1 after=100000\n", "line 1: bad setting after=100000"),
    ("a 1 after=1667h\n", "line 1: bad setting after=1667h"),
    ("a 1 after=-1\n", "line 1: bad setting after=-1"),
    ("a 1 after=1h60m\n", "line 1: bad setting after=1h60m"),
    ("a 1 After=1\n", "line 1: unknown setting After=1"),
    ("a 1 after=1 after=2\n", "line 1: repeated setting after=2"),
    ("a 1 b after=5\nb 1 a\n", "cycle a b a"),
])
def test_faulty_earliest_start(text, fault):
    assert outcome(text, "plan") == (1, "", f"error: {fault}\n")
