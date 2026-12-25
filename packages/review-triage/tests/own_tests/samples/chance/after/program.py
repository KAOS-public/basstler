from __future__ import annotations

import random
import tempfile
import time

VERSION = "1.1"


def words():
    return {"ant", "bee", "cat", "dog"}


def chosen():
    return random.Random(hash("word")).choice(["ant", "bee"])


def directory():
    return tempfile.mkdtemp()


def stamp():
    return f"at {time.time_ns()}"


# A comment is all that changed.
