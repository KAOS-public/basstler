import subprocess
import sys
from pathlib import Path

import pytest

from helpers import output, refusal

MAIN = Path(__file__).resolve().parent.parent / "main.py"
TWO = "players 2"


def test_program_runs():
    done = subprocess.run([sys.executable, MAIN, "replay"],
                          input="players 2\nA place c2\n",
                          capture_output=True, text=True)
    assert done.returncode == 0
    assert done.stdout.splitlines() == [
        ".....", "..A..", ".....", ".....", ".....", "A 1", "B 0", "next B"]


def test_skipped_lines_count():
    assert output("", "# x", "  ", TWO, "B pass", code=1) == [
        "line 5: not your turn"]
    assert output("# only", code=1) == ["line 1: bad header"]


@pytest.mark.parametrize("header", [
    "players 1", "players 5", "players  2", "players 2 ", "players 2 teams",
    "players 3 teams", "players 2 size 2x5", "players 2 size 10x5",
    "players 2 stones 0", "players 2 stones 05", "players 2 stones 51",
    "players 2 stones 8 size 4x4"])
def test_bad_header(header):
    assert refusal(header) == "bad header"


@pytest.mark.parametrize("line, reason", [
    ("A  place a1", "bad move"), ("E place a1", "bad move"),
    ("A place j1", "bad move"), ("A place a0", "bad move"),
    ("A pass x", "bad move"), ("A resign x", "bad move"),
    ("A jump a1", "bad move"), ("undo x", "bad move"),
    ("A undo", "bad move"), ("undo", "nothing to undo"),
    ("B place h9", "not your turn"), ("D pass", "not your turn"),
    ("A place f1", "off board"), ("A raise a1", "not yours"),
    ("wall", "bad move"), ("wall a1 a2", "bad move"),
    ("gem a1", "bad move"), ("gem a1 0", "bad move"),
    ("gem a1 12", "bad move"), ("wall f1", "off board")])
def test_refused_line(line, reason):
    assert refusal(TWO, line) == reason


def test_size():
    header = "players 3 size 7x4"
    assert output(header)[:4] == ["......."] * 4
    assert refusal(header, "A place h2") == "off board"
    assert refusal(header, "A place a5") == "off board"


@pytest.mark.parametrize("setup", ["wall a1", "gem a1 3"])
def test_setup_cell_taken(setup):
    assert refusal(TWO, setup, "wall a1") == "occupied"
    assert refusal(TWO, setup, "gem a1 2") == "occupied"


@pytest.mark.parametrize("play", [
    ["A pass"], ["A resign"], ["A pass", "undo"], ["A place c1"]])
def test_no_setup_after_play(play):
    assert refusal(TWO, *play, "wall a1") == "bad move"
    assert refusal(TWO, *play, "gem a1 1") == "bad move"
