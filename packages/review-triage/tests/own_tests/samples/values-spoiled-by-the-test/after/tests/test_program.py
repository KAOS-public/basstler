from __future__ import annotations

import program
from program import added


def test_call_a_helper_using_a_new_name():
    assert program.call(lambda: program.Names.NEW) == "new"


def test_keep_a_new_function():
    assert program.keep(added) == [added]
