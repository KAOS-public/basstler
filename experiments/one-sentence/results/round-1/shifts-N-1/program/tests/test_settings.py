import pytest
from test_faults import run
from test_plan import planned, planned_for

from faults import Fault
from jobs import Job, parse_jobs


@pytest.mark.parametrize("digit", range(10))
def test_reads_every_priority(digit):
    assert parse_jobs(f"a 1 prio={digit}")[0].priority == digit


def test_priority_is_5_by_default():
    assert parse_jobs("a 1")[0].priority == 5


@pytest.mark.parametrize("line", ["a 1 prio=8 b c", "a 1 b prio=8 c", "a 1 b c prio=8"])
def test_settings_stand_anywhere_among_the_dependencies(line):
    assert parse_jobs(f"{line}\nb 1\nc 1")[0] == Job("a", 1, ("b", "c"), 8)


def test_each_line_has_its_own_settings():
    jobs = parse_jobs("a 1 prio=1\nb 1 prio=2\nc 1")
    assert [job.priority for job in jobs] == [1, 2, 5]


@pytest.mark.parametrize(
    "text, message",
    [
        ("a 1 x=1", "line 1: unknown setting x=1"),
        ("a 1 =5", "line 1: unknown setting =5"),
        ("a 1 =", "line 1: unknown setting ="),
        ("a 1 Prio=5", "line 1: unknown setting Prio=5"),
        ("a 1 PRIO=x", "line 1: unknown setting PRIO=x"),
        ("a 1 b!=1", "line 1: unknown setting b!=1"),
        ("a 1 prio=", "line 1: bad setting prio="),
        ("a 1 prio=10", "line 1: bad setting prio=10"),
        ("a 1 prio=05", "line 1: bad setting prio=05"),
        ("a 1 prio=-1", "line 1: bad setting prio=-1"),
        ("a 1 prio=x", "line 1: bad setting prio=x"),
        ("a 1 prio=١", "line 1: bad setting prio=١"),
        ("a 1 prio=5=5", "line 1: bad setting prio=5=5"),
        ("a 1 prio=5\t", "line 1: bad setting prio=5\t"),
        ("a 1 prio=5 prio=5", "line 1: repeated setting prio=5"),
        ("a 1 prio=1 prio=2 prio=3", "line 1: repeated setting prio=2"),
        ("a 1 prio=1 prio=x", "line 1: bad setting prio=x"),
        ("a 1 prio=x prio=1", "line 1: bad setting prio=x"),
        ("a 1 x=1 b", "line 1: unknown setting x=1"),
        ("a 1 b x=1", "line 1: unknown job b"),
        ("a x prio=x", "line 1: bad length x"),
        ("a prio=1", "line 1: bad length prio=1"),
        ("a=1 1", "line 1: bad name a=1"),
        ("a 1\na 1 x=1", "line 2: duplicate job a"),
    ],
)
def test_reports_faulty_settings(text, message):
    with pytest.raises(Fault) as caught:
        parse_jobs(text)
    assert str(caught.value) == message


def test_setting_fault_prints_one_line_only():
    assert run(b"a 1 Prio=1\n", "plan") == (
        1,
        b"",
        b"error: line 1: unknown setting Prio=1\n",
    )


def test_comment_ends_the_settings():
    assert parse_jobs("a 1 prio=7#prio=x")[0].priority == 7


def test_highest_priority_goes_first():
    assert planned("sweep 10\nbuild 30 prio=8") == "0 30 build\n30 40 sweep\n"


def test_default_stands_between_4_and_6_and_ties_keep_text_order():
    text = "low 1 prio=4\nplain 1\nfive 1 prio=5\nhigh 1 prio=6"
    assert planned(text) == "0 1 high\n1 2 plain\n2 3 five\n3 4 low\n"


def test_priority_does_not_override_dependencies():
    text = "other 1\ntop 1 base prio=9\nbase 1 prio=0"
    assert planned(text) == "0 1 other\n1 2 base\n2 3 top\n"


def test_priority_decides_among_several_workers():
    text = "a 1\nb 1 prio=7\nc 1 prio=9"
    assert planned_for(2, text) == "0 1 c 1\n0 1 b 2\n1 2 a 1\n"
