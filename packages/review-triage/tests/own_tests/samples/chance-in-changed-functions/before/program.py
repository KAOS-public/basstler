from __future__ import annotations

import os
import random
import tempfile
import time


class Box:
    pass


def words():
    return {"ant", "bee", "cat", "dog"}


def joined():
    return " ".join({"ant", "bee", "cat", "dog"})


def chosen():
    return random.choice(range(10**9))


def directory():
    return tempfile.mkdtemp()


def stamp():
    return f"at {time.time_ns()}"


def process():
    return os.getpid()


def box():
    return repr(Box())
