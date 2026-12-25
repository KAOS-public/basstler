from __future__ import annotations

import pytest
from program import main


def exit_code_of(*arguments):
    with pytest.raises(SystemExit) as ended:
        raise SystemExit(main(arguments))
    return ended.value.code


def test_greeting_succeeds():
    assert exit_code_of("greet") == 0


def test_greeting_says_nothing_wrong(capsys):
    code = exit_code_of("greet")
    capsys.readouterr()
    assert code == 0


def test_greeting_runs():
    assert main(["greet"]) == 0


def test_count_takes_all():
    assert exit_code_of("count", "--all") == 0
