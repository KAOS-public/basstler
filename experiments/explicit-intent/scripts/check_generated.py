"""Call stated functions with generated inputs while the checker evaluates their conditions.

Only functions the statement says have no effect beyond their own object are called, each with
values Hypothesis builds from the type hints. Run it through run_generated.sh: no network, and only OUT's folder writable.

usage: check_generated.py STATEMENTS.json SNAPSHOT_FOLDER IMPORT_ROOTS(comma separated) OUT.json EXAMPLES SHARD SHARDS
"""

import functools
import importlib
import inspect
import io
import json
import os
import signal
import sys
import typing
import warnings

import hypothesis
from hypothesis import strategies

sys.path.insert(0, os.path.dirname(__file__))
from statement_checker import Checker

statements_path, root, import_roots, out, examples, shard, shards = sys.argv[1:]
warnings.simplefilter("ignore")
statements = json.load(open(statements_path))
for name in (typing.IO, typing.BinaryIO, io.BytesIO):
    strategies.register_type_strategy(name, strategies.binary(max_size=60).map(io.BytesIO))
strategies.register_type_strategy(float, strategies.floats(-1e6, 1e6, allow_nan=False))
strategies.register_type_strategy(int, strategies.integers(-1000, 1000))
report = {}


def module_of(file):
    for prefix in import_roots.split(","):
        if file.startswith(prefix):
            file = file[len(prefix):]
            break
    return file.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


class TooLong(BaseException):
    pass


def stop(*_):
    raise TooLong


def call_one(one):
    if set(one["effects"]) - {"changes its object", "changes an argument"}:
        return "not called: has effects"
    if any(p["type"] == "" for p in one["parameters"]) or any("Callable" in p["type"] for p in one["parameters"]):
        return "not called: an input has no type to generate from"
    target = importlib.import_module(module_of(one["file"]))
    owner = None
    for part in one["name"].split("."):
        owner, target = target, inspect.getattr_static(target, part) if not inspect.ismodule(target) else vars(target)[part]
    if isinstance(target, (property, functools.cached_property)):
        built = strategies.from_type(owner)
        attribute = one["name"].split(".")[-1]
        call = lambda value: getattr(value, attribute)
    elif isinstance(target, (staticmethod, classmethod)):
        attribute = one["name"].split(".")[-1]
        built, call = strategies.builds(functools.partial, strategies.just(getattr(owner, attribute))), None
    elif inspect.isclass(owner):
        built = strategies.from_type(owner)
        attribute = one["name"].split(".")[-1]
        call = None
        bound = getattr(owner, attribute)
    if not inspect.isclass(owner):
        test_target, needs_self = target, False
    elif isinstance(target, (staticmethod, classmethod)):
        test_target, needs_self = getattr(owner, one["name"].split(".")[-1]), False
    elif call is not None:
        test_target, needs_self = None, True
    else:
        test_target, needs_self = bound, True
    hints = typing.get_type_hints(test_target) if test_target else {}
    required = {p["name"]: strategies.from_type(hints[p["name"]]) for p in one["parameters"] if p["name"] in hints}
    done = {"returned": 0, "raised": 0}

    @hypothesis.settings(max_examples=int(examples), database=None, deadline=None, suppress_health_check=list(hypothesis.HealthCheck))
    @hypothesis.given(strategies.data())
    def attempt(data):
        keywords = {k: data.draw(s) for k, s in required.items()}
        value = data.draw(strategies.from_type(owner)) if needs_self else None
        try:
            if call is not None and needs_self:
                call(value)
            elif needs_self:
                test_target(value, **keywords)
            else:
                test_target(**keywords)
            done["returned"] += 1
        except Exception:
            done["raised"] += 1

    attempt()
    return done


checker = Checker(statements, root, inputs_are_generated=True)
checker.install()
signal.signal(signal.SIGALRM, stop)
silent = io.StringIO()
for one in statements[int(shard) :: int(shards)]:
    place = f"{one['file']}::{one['name']}"
    signal.alarm(3)
    try:
        sys.stdout = sys.stderr = silent
        report[place] = call_one(one)
    except TooLong:
        report[place] = "stopped after 3 seconds"
    except BaseException as error:
        report[place] = f"not called: {type(error).__name__}"
    finally:
        signal.alarm(0)
        sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
checker.write(out)
saved = json.load(open(out))
saved["report"] = report
json.dump(saved, open(out, "w"))
print("called", sum(isinstance(r, dict) for r in report.values()), "of", len(report))
