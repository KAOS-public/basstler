from __future__ import annotations

import program


def test_first_word():
    assert next(iter(program.words())) == "ant"


def test_chosen_word():
    assert program.chosen() == "ant"


def test_directory_is_made():
    assert "tmp" in program.directory()


def test_stamp_is_text():
    assert program.stamp().startswith("at ")
