import io

import pytest

from main import main


def critical(monkeypatch, capsys, text, *options):
    stdin = io.TextIOWrapper(io.BytesIO(text.encode()))
    monkeypatch.setattr("sys.stdin", stdin)
    code = main(["critical", *options])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def printed(*lines):
    return 0, "".join(f"{line}\n" for line in lines), ""


def test_example_of_the_requirement(monkeypatch, capsys):
    text = "paint 20 build\nbuild 30\nwire 20 build\ntest 5 wire\n"
    assert critical(monkeypatch, capsys, text) == printed(
        "build 30", "wire 20", "test 5", "total 55"
    )


@pytest.mark.parametrize("text", ["", "\n # nothing\n", "@worker Anna\n"])
def test_text_without_jobs(monkeypatch, capsys, text):
    assert critical(monkeypatch, capsys, text) == printed("total 0")


def test_one_long_job_beats_a_chain(monkeypatch, capsys):
    text = "a 5\nb 5 a\nc 11\n"
    assert critical(monkeypatch, capsys, text) == printed("c 11", "total 11")


def test_tie_is_decided_by_the_first_job(monkeypatch, capsys):
    # The chain x, y ends in the job standing first, but starts later than b.
    text = "y 5 x\nb 10\nx 5\n"
    assert critical(monkeypatch, capsys, text) == printed("b 10", "total 10")


def test_tie_is_decided_by_the_second_job(monkeypatch, capsys):
    text = "a 5\nd 1 c\nb 6 a\nc 5 a\n"
    assert critical(monkeypatch, capsys, text) == printed(
        "a 5", "b 6", "total 11"
    )
    text = "a 5\nc 5 a\nb 6 a\nd 1 c\n"
    assert critical(monkeypatch, capsys, text) == printed(
        "a 5", "c 5", "d 1", "total 11"
    )


def test_order_of_dependencies_in_a_line_does_not_count(monkeypatch, capsys):
    text = "end 1 q p\np 2\nq 2\n"
    assert critical(monkeypatch, capsys, text) == printed(
        "p 2", "end 1", "total 3"
    )


def test_settings_workers_and_options_have_no_influence(monkeypatch, capsys):
    text = (
        "@worker Anna weld\n@worker Bob\n"
        "Frame 1h prio=0 after=5h due=1 needs=weld\n"
        "coat 30m FRAME\nsweep 80 prio=9\n"
    )
    expected = printed("Frame 60", "coat 30", "total 90")
    assert critical(monkeypatch, capsys, text) == expected
    assert critical(monkeypatch, capsys, text, "--clock", "23:00") == expected


def test_very_long_chain(monkeypatch, capsys):
    count = 5000
    text = "".join(f"j{i} 1 j{i + 1}\n" for i in range(count)) + f"j{count} 1\n"
    lines = [f"j{i} 1" for i in range(count, -1, -1)]
    assert critical(monkeypatch, capsys, text) == printed(
        *lines, f"total {count + 1}"
    )


@pytest.mark.parametrize(
    "text, fault",
    [
        ("a 5\nb\n", "line 2: no length"),
        ("a 5 b\nb 5 a\n", "cycle a b a"),
        ("a 5 needs=weld\n", "no worker can do a"),
    ],
)
def test_faulty_text_prints_only_the_fault(monkeypatch, capsys, text, fault):
    assert critical(monkeypatch, capsys, text) == (1, "", f"error: {fault}\n")


def test_faulty_arguments_go_first(monkeypatch, capsys):
    result = critical(monkeypatch, capsys, "b\n", "--workers", "0")
    assert result == (2, "", "error: bad value for --workers\n")
