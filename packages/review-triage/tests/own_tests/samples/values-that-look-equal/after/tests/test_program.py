from __future__ import annotations

import program


def test_number():
    assert program.number() == 3


def test_truth():
    assert program.truth() == 1


def test_numbers():
    assert next(program.numbers()) == 1
    assert len(list(program.numbers())) == 2


def test_adder():
    assert callable(program.adder())


def test_nested():
    assert program.nested()


def test_remember():
    assert program.remember() is None


def test_stamp():
    assert " at " in program.stamp()


def test_put_one():
    items = []
    program.put_one(items)
    assert len(items) == 1
