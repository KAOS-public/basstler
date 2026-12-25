from __future__ import annotations

import program


def test_file_exists():
    assert (program.HERE / "greetings.txt").exists()


def test_file_is_listed():
    assert "greetings.txt" in program.files()


def test_file_has_one_line():
    assert len(program.lines_of("greetings.txt")) == 1


def test_file_is_read():
    assert program.strict_lines_of("greetings.txt") == ["hello"]
