import io

import pytest

from main import main


def run(monkeypatch, capsys, text, *arguments):
    stdin = io.TextIOWrapper(io.BytesIO(text.encode()))
    monkeypatch.setattr("sys.stdin", stdin)
    code = main(list(arguments))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_first_free_worker_gets_the_job(monkeypatch, capsys):
    text = "@worker Zoe\na 3\nb 1\n  @worker  adam # second\nc 1\n"
    expected = "0 3 a Zoe\n0 1 b adam\n1 2 c adam\n"
    assert run(monkeypatch, capsys, text, "plan") == (0, expected, "")


def test_one_named_worker_is_shown_before_lateness(monkeypatch, capsys):
    text = "a 5 due=1\n@worker a\n"
    assert run(monkeypatch, capsys, text, "plan") == (0, "0 5 a a late 4\n", "")


def test_summary_lists_named_workers_in_their_order(monkeypatch, capsys):
    text = "@worker Anna\n@worker Bo\nx 60\n"
    expected = (
        "jobs 1\nend 60\nwork 60\n"
        "worker Anna busy 60 idle 0\nworker Bo busy 0 idle 60\nlate 0\n"
    )
    assert run(monkeypatch, capsys, text, "summary") == (0, expected, "")


def test_directive_is_not_a_job(monkeypatch, capsys):
    result = run(monkeypatch, capsys, "@worker Anna\na 1 Anna\n", "plan")
    assert result == (1, "", "error: line 2: unknown job Anna\n")


@pytest.mark.parametrize(
    "text, message",
    [
        ("@Worker a", "line 1: unknown directive @Worker"),
        ("@ a", "line 1: unknown directive @"),
        ("@workers", "line 1: unknown directive @workers"),
        ("@worker\ta", "line 1: unknown directive @worker\ta"),
        ("@worker # a", "line 1: no name"),
        ("@worker a! b", "line 1: bad name a!"),
        ("@worker Al\n@worker aL b", "line 2: duplicate worker aL"),
        ("x\n@nope", "line 1: no length"),
        ("@nope\nx", "line 1: unknown directive @nope"),
    ],
)
def test_faults_of_a_directive_line(monkeypatch, capsys, text, message):
    result = run(monkeypatch, capsys, text, "plan")
    assert result == (1, "", f"error: {message}\n")


TWO_WORKERS = "@worker Anna\n@worker Bob\nbuild 30\nsweep 10\n"


@pytest.mark.parametrize(
    "count, output",
    [
        ("1", "0 30 build Anna\n30 40 sweep Anna\n"),
        ("2", "0 30 build Anna\n0 10 sweep Bob\n"),
        ("99", "0 30 build Anna\n0 10 sweep Bob\n"),
    ],
)
def test_only_the_first_named_workers_are_there(monkeypatch, capsys, count, output):
    result = run(monkeypatch, capsys, TWO_WORKERS, "plan", "--workers", count)
    assert result == (0, output, "")


def test_summary_leaves_out_the_missing_workers(monkeypatch, capsys):
    expected = "jobs 2\nend 40\nwork 40\nworker Anna busy 40 idle 0\nlate 0\n"
    result = run(monkeypatch, capsys, TWO_WORKERS, "summary", "--workers", "1")
    assert result == (0, expected, "")


def test_why_waits_for_the_workers_who_are_there(monkeypatch, capsys):
    result = run(monkeypatch, capsys, TWO_WORKERS, "why", "sweep", "--workers", "1")
    assert result == (0, "start 30\nready 0\ndelay 30\n", "")


def test_missing_workers_skills_are_missing(monkeypatch, capsys):
    text = "@worker a\n@worker b s\nj 1 needs=s\n"
    result = run(monkeypatch, capsys, text, "plan", "--workers", "1")
    assert result == (1, "", "error: no worker can do j\n")


@pytest.mark.parametrize(
    "line, message",
    [
        ("@worker b!", "bad name b!"),
        ("@worker b c!", "bad name c!"),
        ("@worker A", "duplicate worker A"),
    ],
)
def test_lines_of_missing_workers_are_checked(monkeypatch, capsys, line, message):
    text = f"@worker a\n{line}\n"
    result = run(monkeypatch, capsys, text, "plan", "--workers", "1")
    assert result == (1, "", f"error: line 2: {message}\n")


def test_cycle_is_still_found_with_named_workers(monkeypatch, capsys):
    result = run(monkeypatch, capsys, "@worker w\na 1 a\n", "plan")
    assert result == (1, "", "error: cycle a a\n")
