"""Evaluate the conditions of statements on every real call made while a program runs.

Outcomes are judged only for calls that met every need: a statement promises nothing for the
others. A need that a project's own test breaks while the function returns normally counts
against the need; one that a generated input breaks does not.

Python's own monitoring reports each call and return of a stated function, so no function is
wrapped or changed. Loaded as a pytest plugin (``-p statement_checker``) it reads
``STATEMENTS`` (a statements file), ``STATED_ROOT`` (the snapshot's folder) and writes the
counts to ``CHECK_OUTPUT``.
"""

import inspect
import json
import os
import sys
import threading
import types
import typing

LIMIT = 300
"""Calls of one function that are evaluated; later ones are skipped to bound the time."""
TOOL = 4


def matches(hint, value):
    """Whether a value has a declared type, looking no deeper than the outer container; None if undecided."""
    if hint is typing.Any:
        return None
    if hint is None or hint is type(None):
        return value is None
    origin = typing.get_origin(hint)
    if origin in (typing.Union, types.UnionType):
        answers = [matches(part, value) for part in typing.get_args(hint)]
        return True if True in answers else None if None in answers else False
    if origin is typing.Literal:
        return value in typing.get_args(hint)
    if hint is float:
        return isinstance(value, (int, float))
    hint = origin or hint
    return isinstance(value, hint) if isinstance(hint, type) else None


class Checker:
    def __init__(self, statements, root, inputs_are_generated=False):
        self.inputs_are_generated = inputs_are_generated
        self.root = root.rstrip("/") + "/"
        self.stated = {(s["file"], s["name"]): s for s in statements}
        self.state = threading.local()
        self.calls, self.counts, self.hints, self.running = {}, {}, {}, {}
        self.compiled = {}
        for key, statement in self.stated.items():
            for kind in ("needs", "outcomes"):
                for index, one in enumerate(statement[kind]):
                    if one["condition"].strip():
                        try:
                            code = compile(one["condition"].strip(), "<condition>", "eval")
                        except (SyntaxError, ValueError) as error:
                            self.note(key, kind, index, "error", repr(error))
                        else:
                            self.compiled.setdefault(key, []).append((kind, index, code))

    def note(self, key, kind, index, outcome, detail=""):
        entry = self.counts.setdefault("::".join(key), {}).setdefault(f"{kind}.{index}", {})
        entry[outcome] = entry.get(outcome, 0) + 1
        if detail and f"{outcome} example" not in entry:
            entry[f"{outcome} example"] = detail[:400]

    def key_of(self, code):
        name = code.co_filename
        if not name.startswith(self.root):
            return None
        key = (name[len(self.root):], code.co_qualname.replace(".<locals>", ""))
        is_stated = key in self.stated and self.stated[key]["line"] == code.co_firstlineno
        return key if is_stated else None

    def start(self, code, offset):
        key = self.key_of(code)
        if key is None:
            return sys.monitoring.DISABLE
        if getattr(self.state, "evaluating", False):
            return None
        if self.calls.get(key, 0) >= LIMIT:
            return None
        self.calls[key] = self.calls.get(key, 0) + 1
        if code.co_flags & (inspect.CO_GENERATOR | inspect.CO_COROUTINE | inspect.CO_ASYNC_GENERATOR):
            return None
        frame = sys._getframe(1)
        while frame.f_code is not code:
            frame = frame.f_back
        count = code.co_argcount + code.co_kwonlyargcount + bool(code.co_flags & 4) + bool(code.co_flags & 8)
        given = {n: frame.f_locals[n] for n in code.co_varnames[:count] if n in frame.f_locals}
        needs = [(i, self.evaluate(c, frame, given)) for k, i, c in self.compiled.get(key, ()) if k == "needs"]
        self.running[id(frame)] = (key, given, needs)
        return None

    def evaluate(self, compiled, frame, names):
        self.state.evaluating = True
        try:
            return bool(eval(compiled, {**frame.f_globals, **names})), ""
        except BaseException as error:
            return None, repr(error)[:200]
        finally:
            self.state.evaluating = False

    def leave(self, code):
        frame = sys._getframe(2)
        while frame is not None and frame.f_code is not code:
            frame = frame.f_back
        return (None, None) if frame is None else (frame, self.running.pop(id(frame), None))

    def finish(self, code, offset, result):
        if getattr(self.state, "evaluating", False):
            return
        frame, running = self.leave(code)
        if running is None:
            return
        key, given, needs = running
        needs_met = all(truth is not False for _, (truth, _) in needs)
        for index, (truth, error) in needs:
            if truth is not False or not self.inputs_are_generated:
                self.record(key, "needs", index, truth, error, given, None)
        if not needs_met:
            self.note(key, "outcomes", "all", "not judged: a need was false")
            return
        for kind, index, compiled in self.compiled.get(key, ()):
            if kind == "outcomes":
                truth, error = self.evaluate(compiled, frame, {**given, "result": result})
                self.record(key, kind, index, truth, error, given, result)
        self.check_type(key, code, frame, result)

    def record(self, key, kind, index, truth, error, given, result):
        if truth is None:
            self.note(key, kind, index, "error", error)
        elif truth:
            self.note(key, kind, index, "held")
        else:
            self.state.evaluating = True
            try:
                detail = f"given {given!r} result {result!r}"
            except BaseException as failure:
                detail = f"unprintable {type(failure).__name__}"
            finally:
                self.state.evaluating = False
            self.note(key, kind, index, "false", detail)

    def check_type(self, key, code, frame, result):
        self.state.evaluating = True
        try:
            if key not in self.hints:
                hint = self.stated[key]["returns"]
                self.hints[key] = eval(hint, {**vars(typing), **frame.f_globals}) if hint else typing.Any
            answer = matches(self.hints[key], result)
        except BaseException:
            answer = None
            self.hints[key] = typing.Any
        finally:
            self.state.evaluating = False
        if answer is not None:
            self.note(key, "returns", 0, "held" if answer else "false", "" if answer else type(result).__name__)

    def unwind(self, code, offset, exception):
        if not getattr(self.state, "evaluating", False):
            frame, running = self.leave(code)
            if running is not None:
                for index, (truth, _) in running[2]:
                    self.note(running[0], "needs", index, "raised when true" if truth else "raised when false")
                self.note(running[0], "raises", 0, type(exception).__name__)

    def guarded(self, method, disables=False):
        def callback(*arguments):
            try:
                answer = method(*arguments)
            except Exception as error:
                self.counts.setdefault("checker errors", {}).setdefault(repr(error)[:200], 0)
                self.counts["checker errors"][repr(error)[:200]] += 1
                return None
            return answer if disables else None

        return callback

    def install(self):
        monitoring, events = sys.monitoring, sys.monitoring.events
        monitoring.use_tool_id(TOOL, "statement checker")
        monitoring.register_callback(TOOL, events.PY_START, self.guarded(self.start, True))
        monitoring.register_callback(TOOL, events.PY_RETURN, self.guarded(self.finish))
        monitoring.register_callback(TOOL, events.PY_UNWIND, self.guarded(self.unwind))
        monitoring.set_events(TOOL, events.PY_START | events.PY_RETURN | events.PY_UNWIND)

    def write(self, path):
        sys.monitoring.set_events(TOOL, 0)
        with open(path, "w", encoding="utf-8") as file:
            json.dump({"calls": {"::".join(k): n for k, n in self.calls.items()}, "counts": self.counts}, file)


def pytest_configure(config):
    checker = Checker(json.load(open(os.environ["STATEMENTS"])), os.environ["STATED_ROOT"])
    checker.install()
    config.statement_checker = checker


def pytest_unconfigure(config):
    config.statement_checker.write(os.environ["CHECK_OUTPUT"].replace("PID", str(os.getpid())))
