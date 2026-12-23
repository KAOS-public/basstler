import io

import pytest

from main import main


def summarize(monkeypatch, capsys, text, *options):
    stdin = io.TextIOWrapper(io.BytesIO(text.encode()))
    monkeypatch.setattr("sys.stdin", stdin)
    code = main(["summary", *options])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def totals(*lines):
    return 0, "".join(f"{line}\n" for line in lines), ""


def test_example_of_the_requirement(monkeypatch, capsys):
    text = "build 40\nsweep 20\npaint 20 build\n"
    assert summarize(monkeypatch, capsys, text, "--workers", "2") == totals(
        "jobs 3",
        "end 60",
        "work 80",
        "worker 1 busy 60 idle 0",
        "worker 2 busy 20 idle 40",
        "late 0",
    )


def test_one_worker_line_without_the_option(monkeypatch, capsys):
    assert summarize(monkeypatch, capsys, "a 1h\nb 30m a\n") == totals(
        "jobs 2", "end 90", "work 90", "worker 1 busy 90 idle 0", "late 0"
    )


def test_workers_without_a_job_are_listed(monkeypatch, capsys):
    assert summarize(monkeypatch, capsys, "a 5", "--workers", "3") == totals(
        "jobs 1",
        "end 5",
        "work 5",
        "worker 1 busy 5 idle 0",
        "worker 2 busy 0 idle 5",
        "worker 3 busy 0 idle 5",
        "late 0",
    )


def test_time_waiting_between_jobs_is_idle(monkeypatch, capsys):
    text = "a 2\nb 5\nc 1 b\nd 1 b\n"
    assert summarize(monkeypatch, capsys, text, "--workers", "2") == totals(
        "jobs 4",
        "end 6",
        "work 9",
        "worker 1 busy 6 idle 0",
        "worker 2 busy 3 idle 3",
        "late 0",
    )


@pytest.mark.parametrize("text", ["", "\n  # nothing\n"])
def test_text_without_jobs(monkeypatch, capsys, text):
    assert summarize(monkeypatch, capsys, text, "--workers", "2") == totals(
        "jobs 0",
        "end 0",
        "work 0",
        "worker 1 busy 0 idle 0",
        "worker 2 busy 0 idle 0",
        "late 0",
    )


def test_faulty_text_prints_only_the_fault(monkeypatch, capsys):
    result = summarize(monkeypatch, capsys, "a 5\nb\n")
    assert result == (1, "", "error: line 2: no length\n")


def test_faulty_arguments_go_first(monkeypatch, capsys):
    result = summarize(monkeypatch, capsys, "b\n", "--workers", "0")
    assert result == (2, "", "error: bad value for --workers\n")
