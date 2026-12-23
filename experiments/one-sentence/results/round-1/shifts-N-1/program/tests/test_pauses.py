import pytest
from test_workers import run

from faults import Fault
from jobs import parse_text
from pauses import Pause


def output(monkeypatch, capsys, text, *arguments):
    code, out, err = run(monkeypatch, capsys, text, *(arguments or ("plan",)))
    assert (code, err) == (0, "")
    return out


def test_example_of_the_requirement(monkeypatch, capsys):
    text = "build 30\npaint 20 build\n@pause 40 10\n"
    expected = "0 30 build\n40 50 @pause\n50 70 paint\n"
    assert output(monkeypatch, capsys, text) == expected


def test_job_may_end_at_the_start_and_start_at_the_end(monkeypatch, capsys):
    text = "@pause 10 5\na 10\nb 1\n"
    expected = "0 10 a\n10 15 @pause\n15 16 b\n"
    assert output(monkeypatch, capsys, text) == expected


def test_next_in_turn_is_taken_instead(monkeypatch, capsys):
    text = "long 20 prio=9\nshort 10\n@pause 10 5\n"
    expected = "0 10 short\n10 15 @pause\n15 35 long\n"
    assert output(monkeypatch, capsys, text) == expected


def test_overlapping_and_adjacent_pauses(monkeypatch, capsys):
    text = "a 5\n@pause 8 4\n@pause 0 10\n@pause 12 1\n@pause 8 1\n"
    expected = "0 10 @pause\n8 12 @pause\n8 9 @pause\n12 13 @pause\n13 18 a\n"
    assert output(monkeypatch, capsys, text) == expected


def test_gap_too_short_between_pauses_is_skipped(monkeypatch, capsys):
    text = "a 5\n@pause 2 2\n@pause 8 2\n"
    expected = "2 4 @pause\n8 10 @pause\n10 15 a\n"
    # From minute 4 to 8 there is room for 4 minutes only.
    assert output(monkeypatch, capsys, text) == expected


def test_pauses_hold_for_all_workers(monkeypatch, capsys):
    text = "a 5\nb 5\nc 5\n@pause 7 1\n"
    expected = "0 5 a 1\n0 5 b 2\n7 8 @pause\n8 13 c 1\n"
    assert output(monkeypatch, capsys, text, "plan", "--workers", "2") == expected


def test_pause_from_the_last_end_on_is_not_printed(monkeypatch, capsys):
    text = "a 5\n@pause 5 1\n@pause 50 1\n"
    assert output(monkeypatch, capsys, text) == "0 5 a\n"


def test_no_jobs_no_pause_lines(monkeypatch, capsys):
    assert output(monkeypatch, capsys, "@pause 0 5\n") == ""


def test_pauses_are_idle_time(monkeypatch, capsys):
    text = "a 30\nb 20 a\n@pause 40 10\n@pause 100 5\n"
    expected = "jobs 2\nend 70\nwork 50\nworker 1 busy 50 idle 20\nlate 0\n"
    assert output(monkeypatch, capsys, text, "summary") == expected


def test_critical_ignores_pauses(monkeypatch, capsys):
    result = output(monkeypatch, capsys, "a 5\n@pause 0 9\n", "critical")
    assert result == "a 5\ntotal 5\n"


def test_clock_and_forms_of_time(monkeypatch, capsys):
    text = "a 2h\n@pause 1h 30m\n"
    expected = "23:00 23:30 @pause\n23:30 01:30+1 a\n"
    result = output(monkeypatch, capsys, text, "plan", "--clock", "22:00")
    assert result == expected


def test_limits_are_read():
    text = "@pause 0 99999\n@pause 99999 1"
    assert parse_text(text).pauses == (Pause(0, 99999), Pause(99999, 1))


@pytest.mark.parametrize(
    "pause_line, message",
    [
        ("@pause", "no time"),
        ("@pause x", "bad time x"),
        ("@pause 100000 1", "bad time 100000"),
        ("@pause x y z", "bad time x"),
        ("@pause 1", "no length"),
        ("@pause 1 0", "bad length 0"),
        ("@pause 1 100000 z", "bad length 100000"),
        ("@pause 1 2 z w", "unexpected word z"),
        ("@Pause 1 2", "unknown directive @Pause"),
    ],
)
def test_faults_of_the_line(pause_line, message):
    with pytest.raises(Fault) as caught:
        parse_text(f"a 1\n{pause_line}")
    assert str(caught.value) == f"line 2: {message}"
