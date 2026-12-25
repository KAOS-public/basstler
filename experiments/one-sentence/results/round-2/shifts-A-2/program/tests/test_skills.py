import pytest

from test_faults import assert_fault
from test_plan import assert_output, assert_plan


@pytest.mark.parametrize(
    "text, expected",
    [
        ("@worker Anna\n@worker Bob weld\nframe 30 needs=weld\nsweep 10\n",
         "0 10 sweep Anna\n0 30 frame Bob\n"),
        # The first free worker who can, though an earlier one is free.
        ("@worker A\n@worker B x\n@worker C x\na 1 needs=x\n", "0 1 a B\n"),
        # All the skills are needed.
        ("@worker A x\n@worker B y\n@worker C y x\na 1 needs=x,y\n",
         "0 1 a C\n"),
        # A waiting job is passed over, and has its turn again later.
        ("@worker A x\n@worker B\na 2 needs=x\nb 2 needs=x prio=4\n"
         "c 1 prio=0\n",
         "0 2 a A\n0 1 c B\n2 4 b A\n"),
        # Turns go across different needs: priority, then the text.
        ("@worker A x y\na 1 needs=x\nb 1 needs=y prio=9\nc 1\n"
         "d 1 needs=y\n",
         "0 1 b A\n1 2 a A\n2 3 c A\n3 4 d A\n"),
        # A job may wait although its worker is the only one busy.
        ("@worker A\n@worker B x\na 3 prio=9 needs=x\nb 1 needs=x\nc 1\n",
         "0 1 c A\n0 3 a B\n3 4 b B\n"),
        # Twice is as once, and case does not matter.
        ("@worker A Weld weld\na 1 needs=WELD,weld\n", "0 1 a A\n"),
        # A skill may share its name with a job or a worker.
        ("@worker a a\na 1 needs=a\n", "0 1 a a\n"),
        ("@worker A x # y!\na 1 needs=x # needs=y\n", "0 1 a A\n"),
    ],
)
def test_plan(text, expected):
    assert_plan(text, expected)


def test_summary():
    assert_output(
        "@worker A\n@worker B x\na 5 needs=x\n",
        "jobs 1\nend 5\nwork 5\nworker A busy 0 idle 5\n"
        "worker B busy 5 idle 0\nlate 0\n",
        "summary")


@pytest.mark.parametrize(
    "text, fault",
    [
        ("@worker A b! c?", "line 1: bad name b!"),
        ("@worker A x needs=x", "line 1: bad name needs=x"),
        ("@worker A x,y", "line 1: bad name x,y"),
        ("@worker A abcdefghijklmnopqrstu",
         "line 1: bad name abcdefghijklmnopqrstu"),
        ("@worker A\n@worker a b!", "line 2: duplicate worker a"),
        ("a 1 needs=", "line 1: bad setting needs="),
        ("a 1 needs=x,", "line 1: bad setting needs=x,"),
        ("a 1 needs=x,,y", "line 1: bad setting needs=x,,y"),
        ("a 1 needs=x!", "line 1: bad setting needs=x!"),
        ("a 1 needs=x=y", "line 1: bad setting needs=x=y"),
        ("a 1 needs=x needs=x", "line 1: repeated setting needs=x"),
        ("a 1 needs=x", "no worker can do a"),
        # No one worker has both.
        ("@worker A x\n@worker B y\na 1 needs=x,y", "no worker can do a"),
        # The first such job in the text, whatever its turn.
        ("a 1\nb 1 needs=x\nc 1 needs=x prio=9", "no worker can do b"),
        # Before a cycle, but after the faults of lines.
        ("a 1 a\nb 1 needs=x", "no worker can do b"),
        ("a 1 needs=x\nb", "line 2: no length"),
    ],
)
def test_fault(text, fault):
    assert_fault(text, fault)


@pytest.mark.parametrize("command", ["plan", "summary"])
def test_numbered_workers_have_no_skills(command):
    assert_fault("a 1 needs=x", "no worker can do a", command,
                 "--workers", "2")


def test_skills_of_the_workers_who_are_there_count():
    assert_plan("@worker A x\n@worker B\na 1 needs=x\n", "0 1 a A\n",
                "--workers", "1")
