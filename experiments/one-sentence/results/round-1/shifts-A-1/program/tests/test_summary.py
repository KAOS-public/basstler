import pytest

from test_plan import outcome


@pytest.mark.parametrize("text, arguments, expected", [
    ("build 40\nsweep 20\npaint 20 build\n", ["--workers", "2"],
     "jobs 3\nend 60\nwork 80\n"
     "worker 1 busy 60 idle 0\nworker 2 busy 20 idle 40\nlate 0\n"),
    # Without the option there is only worker 1.
    ("build 40\nsweep 20\npaint 20 build\n", [],
     "jobs 3\nend 80\nwork 80\nworker 1 busy 80 idle 0\nlate 0\n"),
    # Workers without a job are listed too.
    ("a 1h\n", ["--workers", "3"],
     "jobs 1\nend 60\nwork 60\nworker 1 busy 60 idle 0\n"
     "worker 2 busy 0 idle 60\nworker 3 busy 0 idle 60\nlate 0\n"),
    # The job that starts last is not the one that ends last.
    ("a 10\nb 1\nc 1\n", ["--workers", "2"],
     "jobs 3\nend 10\nwork 12\n"
     "worker 1 busy 10 idle 0\nworker 2 busy 2 idle 8\nlate 0\n"),
    # Time spent waiting before a job counts as idle.
    ("a 2\nb 3 a\n", ["--workers", "2"],
     "jobs 2\nend 5\nwork 5\n"
     "worker 1 busy 5 idle 0\nworker 2 busy 0 idle 5\nlate 0\n"),
    # The plan heeds priorities.
    ("a 1\nb 2\nc 3 prio=9\n", ["--workers", "2"],
     "jobs 3\nend 3\nwork 6\n"
     "worker 1 busy 3 idle 0\nworker 2 busy 3 idle 0\nlate 0\n"),
    ("", [], "jobs 0\nend 0\nwork 0\nworker 1 busy 0 idle 0\nlate 0\n"),
    ("# nothing\n\n", ["--workers", "2"],
     "jobs 0\nend 0\nwork 0\n"
     "worker 1 busy 0 idle 0\nworker 2 busy 0 idle 0\nlate 0\n"),
])
def test_summary(text, arguments, expected):
    assert outcome(text, "summary", *arguments) == (0, expected, "")


@pytest.mark.parametrize("text, arguments, code, fault", [
    ("a\n", [], 1, "line 1: no length"),
    ("a 1 a\n", [], 1, "cycle a a"),
    ("a\n", ["--workers", "0"], 2, "bad value for --workers"),
    ("a\n", ["extra"], 2, "unexpected argument extra"),
])
def test_faulty_summary(text, arguments, code, fault):
    assert outcome(text, "summary", *arguments) == (code, "", f"error: {fault}\n")
