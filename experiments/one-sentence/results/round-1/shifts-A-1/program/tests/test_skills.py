import pytest

from test_plan import outcome


@pytest.mark.parametrize("text, expected", [
    ("@worker Anna\n@worker Bob weld\nframe 30 needs=weld\nsweep 10\n",
     "0 10 sweep Anna\n0 30 frame Bob\n"),
    # A job no free worker can do waits, and the next one in turn is looked at.
    ("@worker a x\n@worker b\nj 5 needs=x\nk 5 needs=x\nl 5\n",
     "0 5 j a\n0 5 l b\n5 10 k a\n"),
    # All skills are needed.
    ("@worker a x\n@worker b y\n@worker c y x z\nj 1 needs=x,y\n",
     "0 1 j c\n"),
    # The first free worker who can, though later ones have fewer skills.
    ("@worker a x y\n@worker b x\nj 1 needs=x\n", "0 1 j a\n"),
    # Twice changes nothing, and case does not matter.
    ("@worker a Weld weld\nj 1 needs=WELD,weld\n", "0 1 j a\n"),
    # Priority decides the turn among jobs with different needs.
    ("@worker a x y\nj 1 needs=x\nk 1 needs=y prio=9\nl 1 prio=7\n",
     "0 1 k a\n1 2 l a\n2 3 j a\n"),
    # Equal priority: the order of the text, over different needs.
    ("@worker a x\nj 1 needs=x\nk 1\nl 1 needs=x\n",
     "0 1 j a\n1 2 k a\n2 3 l a\n"),
    # A free worker takes a held job while another job waits for a busy one.
    ("@worker a x\n@worker b\nj 10 needs=x\nk 1 needs=x\nl 1 after=3\n",
     "0 10 j a\n3 4 l b\n10 11 k a\n"),
])
def test_plan_with_skills(text, expected):
    assert outcome(text, "plan") == (0, expected, "")


def test_summary_with_skills():
    assert outcome("@worker a\n@worker b x\nj 5 needs=x\n", "summary") == (
        0, "jobs 1\nend 5\nwork 5\nworker a busy 0 idle 5\n"
           "worker b busy 5 idle 0\nlate 0\n", "")


@pytest.mark.parametrize("text, fault", [
    ("@worker a x y!\n", "line 1: bad name y!"),
    ("@worker a x=1\n", "line 1: bad name x=1"),
    ("@worker a x,y\n", "line 1: bad name x,y"),
    ("@worker a\n@worker A y!\n", "line 2: duplicate worker A"),
    ("j 1 needs=\n", "line 1: bad setting needs="),
    ("j 1 needs=a,\n", "line 1: bad setting needs=a,"),
    ("j 1 needs=a,,b\n", "line 1: bad setting needs=a,,b"),
    ("j 1 needs=a!\n", "line 1: bad setting needs=a!"),
    ("j 1 needs=a needs=a\n", "line 1: repeated setting needs=a"),
    ("j 1 Needs=a\n", "line 1: unknown setting Needs=a"),
])
def test_faulty_skills(text, fault):
    assert outcome(text, "plan") == (1, "", f"error: {fault}\n")


@pytest.mark.parametrize("command", ["plan", "summary"])
@pytest.mark.parametrize("text, arguments, fault", [
    # The first such job in the text, spelled as on its line.
    ("@worker a x\nok 1\nBig 1 needs=x,y\nz 1 needs=z prio=9\n", [],
     "no worker can do Big"),
    # Numbered workers have no skills.
    ("j 1 needs=x\n", [], "no worker can do j"),
    ("j 1 needs=x\n", ["--workers", "3"], "no worker can do j"),
    # A skill only a missing worker has is nobody's.
    ("@worker a\n@worker b x\nj 1 needs=x\n", ["--workers", "1"],
     "no worker can do j"),
    ("a 1 a\nj 1 needs=x\n", [], "no worker can do j"),
    ("j 1 needs=x\nk x\n", [], "line 2: bad length x"),
])
def test_faults_of_the_whole_text(command, text, arguments, fault):
    assert outcome(text, command, *arguments) == (1, "", f"error: {fault}\n")
