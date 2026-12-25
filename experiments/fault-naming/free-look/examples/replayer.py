"""While a project's own tests run, call every changed function again with copies of its arguments, as they were and changed a little, and write down what comes out.

The ways of changing a value were fixed before any outcome was looked at. TARGETS and OUTCOMES are environment variables.
"""
import asyncio, copy, functools, importlib, inspect, itertools, json, os, re, signal, sys

TARGETS = json.loads(os.environ["TARGETS"]); OUT = open(os.environ["OUTCOMES"], "a", encoding="utf-8")
CALLS_A_FUNCTION, CALLS_A_TEST, CHANGED_COPIES, SECONDS = 60, 3, 24, 2
state = {"test": "", "busy": False}; seen = {}; missing = []

def shown(value):
    try: text = repr(value)
    except BaseException as e: text = f"<repr raises {type(e).__name__}>"
    text = re.sub(r"0x[0-9a-f]{6,}", "0x", text)
    fields = getattr(value, "__dict__", None)
    if fields and re.fullmatch(r"<.* object at 0x>", text): text += " " + re.sub(r"0x[0-9a-f]{6,}", "0x", str({k: shown_short(v) for k, v in list(fields.items())[:20]}))
    return text[:1500]
def shown_short(v):
    try: return repr(v)[:120]
    except BaseException: return "?"

def variants(v):
    """The changed copies of one value."""
    if v is None: return
    yield "none", None
    if isinstance(v, bool): yield "not", not v
    elif isinstance(v, int): yield from (("zero", 0), ("minus", -v), ("minus one", -1), ("plus one", v + 1), ("large", 10**9))
    elif isinstance(v, float): yield from (("zero", 0.0), ("minus", -v), ("nan", float("nan")))
    elif type(v) is str: yield from (("empty", ""), ("space before", " " + v), ("twice", v + v), ("upper", v.upper()), ("not ascii", v + "é"))
    elif type(v) is bytes: yield from (("empty", b""), ("twice", v + v))
    elif type(v) in (list, tuple):
        t = type(v)
        yield "empty", t()
        if v:
            yield "last dropped", t(v[:-1]); yield "first twice", t([v[0], *v]); yield "reversed", t(reversed(v)); yield "none added", t([*v, None])
            for n, w in itertools.islice(variants(v[0]), 1, 5): yield "first " + n, t([w, *v[1:]])
    elif type(v) is dict:
        yield "empty", {}
        if v:
            k = next(iter(v)); yield "first dropped", {a: b for a, b in v.items() if a != k}; yield "first none", {**v, k: None}
        yield "one more", {**v, "extra": 1}
    elif type(v) in (set, frozenset): yield "empty", type(v)()

def plans(function, args, kwargs, is_method):
    yield "as it was", args, kwargs
    each = [[(f"argument {i}", n, w, i) for n, w in variants(a)] for i, a in enumerate(args) if not (is_method and i == 0)] + [[(k, n, w, k) for n, w in variants(a)] for k, a in kwargs.items()]
    # one kind of change of every argument in turn, so that many arguments share the limit
    for label, n, w, place in itertools.islice((x for row in itertools.zip_longest(*each) for x in row if x), CHANGED_COPIES):
        a, k = list(args), dict(kwargs)
        if isinstance(place, int): a[place] = w
        else: k[place] = w
        yield f"{label}: {n}", tuple(a), k

def own_copy(value):
    # what cannot be copied deeply is copied one level deep, or else shared
    for way in (copy.deepcopy, copy.copy):
        try: return way(value)
        except Exception: pass
    return value

class TooLong(BaseException): pass
def alarm(*_): raise TooLong()

def note(name, number, label, given, outcome, after):
    OUT.write(json.dumps([state["test"], name, number, label, given, outcome, after]) + "\n"); OUT.flush()

def prepared(function, name, args, kwargs, is_method):
    """The copies to call with, or nothing when this call is not to be repeated."""
    count = seen.setdefault(name, {}); here = count.get(state["test"], 0)
    if state["busy"] or not state["test"] or here >= CALLS_A_TEST or sum(count.values()) >= CALLS_A_FUNCTION: return None
    count[state["test"]] = here + 1; state["busy"] = True
    try:
        found = []
        for label, a, k in plans(function, args, kwargs, is_method):
            try: found.append((here, label, tuple(own_copy(x) for x in a), {n: own_copy(x) for n, x in k.items()}))
            except BaseException as e:
                if label == "as it was": note(name, here, "cannot copy", "", type(e).__name__, ""); return None
        return found
    finally: state["busy"] = False

def outcome_of(call):
    old = signal.signal(signal.SIGALRM, alarm); signal.setitimer(signal.ITIMER_REAL, SECONDS)
    try:
        result = call()
        if inspect.isgenerator(result): result = list(itertools.islice(result, 50))
        return "gives " + shown(result)
    except TooLong: return "takes too long"
    except BaseException as e: return f"raises {type(e).__name__}: {re.sub('0x[0-9a-f]{6,}', '0x', str(e))[:300]}"
    finally: signal.setitimer(signal.ITIMER_REAL, 0); signal.signal(signal.SIGALRM, old)

def wrapped(function, name, is_method):
    if inspect.iscoroutinefunction(function):
        @functools.wraps(function)
        async def again(*args, **kwargs):
            for number, label, a, k in prepared(function, name, args, kwargs, is_method) or ():
                given = shown((a[1:] if is_method else a, k)); state["busy"] = True
                try: outcome = "gives " + shown(await asyncio.wait_for(function(*a, **k), SECONDS))
                except asyncio.CancelledError: raise
                except BaseException as e: outcome = f"raises {type(e).__name__}: {str(e)[:300]}"
                finally: state["busy"] = False
                note(name, number, label, given, outcome, shown((a, k)))
            return await function(*args, **kwargs)
    else:
        @functools.wraps(function)
        def again(*args, **kwargs):
            for number, label, a, k in prepared(function, name, args, kwargs, is_method) or ():
                given = shown((a[1:] if is_method else a, k)); state["busy"] = True
                try: outcome = outcome_of(lambda: function(*a, **k))
                finally: state["busy"] = False
                note(name, number, label, given, outcome, shown((a, k)))
            return function(*args, **kwargs)
    return again

def install():
    for module, qualified in TARGETS:
        name = f"{module}.{qualified}"
        try:
            owner = importlib.import_module(module)
            for part in qualified.split(".")[:-1]: owner = getattr(owner, part)
            last = qualified.split(".")[-1]; raw = inspect.getattr_static(owner, last)
        except BaseException as e: missing.append(name); note(name, 0, "not found", "", type(e).__name__, ""); continue
        in_class = inspect.isclass(owner)
        if isinstance(raw, staticmethod): new = staticmethod(wrapped(raw.__func__, name, False))
        elif isinstance(raw, classmethod): new = classmethod(wrapped(raw.__func__, name, True))
        elif isinstance(raw, property) and raw.fget: new = property(wrapped(raw.fget, name, True), raw.fset, raw.fdel, raw.__doc__)
        elif inspect.isfunction(raw): new = wrapped(raw, name, in_class)
        else: note(name, 0, "not a function", "", type(raw).__name__, ""); continue
        try: setattr(owner, last, new)
        except BaseException as e: note(name, 0, "cannot replace", "", type(e).__name__, ""); continue
        note(name, 0, "watched", "", "", "")
        if not in_class:
            for m in list(sys.modules.values()):
                for k, v in list(getattr(m, "__dict__", {}).items()):
                    if v is raw: 
                        try: setattr(m, k, new)
                        except BaseException: pass

# %% how the tests start it
def pytest_collection_finish(session): install()
def pytest_runtest_setup(item): state["test"] = item.nodeid
def pytest_runtest_teardown(item): state["test"] = ""

def under_unittest():
    import unittest
    run = unittest.TestCase.run
    def running(self, *a, **k):
        if not state.get("ready"): state["ready"] = True; install()
        state["test"] = self.id()
        try: return run(self, *a, **k)
        finally: state["test"] = ""
    unittest.TestCase.run = running
