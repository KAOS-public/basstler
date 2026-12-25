from __future__ import annotations


class Names:
    OLD = "old"
    NEW = "new"


def added():
    return 1


def call(helper):
    assert True
    return helper()


def keep(value):
    assert True
    return [value]
