import pytest
from test_workers import run


@pytest.mark.parametrize(
    "text, arguments, output",
    [
        (
            "@worker Anna\n@worker Bob\nsweep 10 on=bob\nbuild 5\n",
            [],
            "0 5 build Anna\n0 10 sweep Bob\n",
        ),
        ("a 5 on=2", ["--workers", "3"], "0 5 a 2\n"),
        ("a 5 on=1", [], "0 5 a\n"),
        ("a 5 on=1", ["--workers", "2"], "0 5 a 1\n"),
        ("@worker Bob weld\na 5 on=BOB needs=weld", [], "0 5 a Bob\n"),
        # A job waits for its worker, though another is free.
        (
            "a 5 on=2\nb 3 on=2\nc 1",
            ["--workers", "2"],
            "0 1 c 1\n0 5 a 2\n5 8 b 2\n",
        ),
    ],
)
def test_only_the_named_worker_does_the_job(
    monkeypatch, capsys, text, arguments, output
):
    result = run(monkeypatch, capsys, text, "plan", *arguments)
    assert result == (0, output, "")


@pytest.mark.parametrize(
    "text, arguments, message",
    [
        ("a 1 on=2", [], "unknown worker 2"),
        ("a 1 on=3", ["--workers", "2"], "unknown worker 3"),
        ("a 1 on=02", ["--workers", "3"], "unknown worker 02"),
        ("@worker Anna\na 1 on=1", [], "unknown worker 1"),
        ("a 1 on=Zed\nb 1 on=Amy", [], "unknown worker Zed"),
        # Order of faults.
        ("@worker a\n@worker b\nj 1 on=B", ["--workers", "1"], "unknown worker B"),
        ("a 1 needs=s\nb 1 b on=x", [], "unknown worker x"),
        ("@worker a\n@worker b s\nj 1 on=a needs=s", [], "no worker can do j"),
        ("a 1 on=x\nb", [], "line 2: no length"),
        # Faults of the line.
        ("a 1 on=", [], "line 1: bad setting on="),
        ("a 1 on=_x", [], "line 1: bad setting on=_x"),
        ("a 1 on=x,y", [], "line 1: bad setting on=x,y"),
        ("a 1 on=1 on=1", [], "line 1: repeated setting on=1"),
        ("a 1 On=1", [], "line 1: unknown setting On=1"),
    ],
)
def test_faults(monkeypatch, capsys, text, arguments, message):
    result = run(monkeypatch, capsys, text, "plan", *arguments)
    assert result == (1, "", f"error: {message}\n")


def test_critical_checks_workers_as_every_command_does(monkeypatch, capsys):
    text = "a 1 on=2"
    result = run(monkeypatch, capsys, text, "critical")
    assert result == (1, "", "error: unknown worker 2\n")
    result = run(monkeypatch, capsys, text, "critical", "--workers", "2")
    assert result == (0, "a 1\ntotal 1\n", "")
