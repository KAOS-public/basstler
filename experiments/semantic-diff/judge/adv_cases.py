import textwrap
CASES={}
def add(n,common=None,before=None,after=None):
    CASES[n]=({**(common or {}),**before},{**(common or {}),**after})

add("moved_without_import",
 {"main.py":"""
    try:
        from b import area
    except ImportError:
        from a import area
    print(area(2))
    """},
 {"a.py":"""
    import math


    def area(r):
        return round(math.pi * r * r, 2)


    def other():
        return math.e
    """,
  "b.py":"""
    def two():
        return 2
    """},
 {"a.py":"""
    import math


    def other():
        return math.e
    """,
  "b.py":"""
    def two():
        return 2


    def area(r):
        return round(math.pi * r * r, 2)
    """})

add("helper_left_behind",
 {"main.py":"""
    try:
        from b import total
    except ImportError:
        from a import total
    print(total([1, 2]))
    """},
 {"a.py":"""
    def _twice(x):
        return 2 * x


    def total(xs):
        return sum(_twice(x) for x in xs)
    """,
  "b.py":"""
    def two():
        return 2
    """},
 {"a.py":"""
    def _twice(x):
        return 2 * x
    """,
  "b.py":"""
    def two():
        return 2


    def total(xs):
        return sum(_twice(x) for x in xs)
    """})

add("name_other_meaning",
 {"main.py":"""
    try:
        from b import allowed
    except ImportError:
        from a import allowed
    print(allowed(50))
    """},
 {"a.py":"""
    LIMIT = 10


    def allowed(n):
        return n <= LIMIT


    def other():
        return LIMIT
    """,
  "b.py":"""
    LIMIT = 100


    def two():
        return 2
    """},
 {"a.py":"""
    LIMIT = 10


    def other():
        return LIMIT
    """,
  "b.py":"""
    LIMIT = 100


    def two():
        return 2


    def allowed(n):
        return n <= LIMIT
    """})

add("moved_uses_dunder_name",
 {"main.py":"""
    try:
        from b import who
    except ImportError:
        from a import who
    print(who())
    """},
 {"a.py":"""
    def who():
        return __name__


    def other():
        return 1
    """,
  "b.py":"""
    def two():
        return 2
    """},
 {"a.py":"""
    def other():
        return 1
    """,
  "b.py":"""
    def two():
        return 2


    def who():
        return __name__
    """})

add("moved_uses_module_logger",
 {"main.py":"""
    import logging, sys
    logging.basicConfig(stream=sys.stdout, format="%(name)s %(message)s")
    try:
        from b import warn
    except ImportError:
        from a import warn
    warn()
    """},
 {"a.py":"""
    import logging

    logger = logging.getLogger(__name__)


    def warn():
        logger.warning("low")


    def other():
        logger.warning("other")
    """,
  "b.py":"""
    import logging

    logger = logging.getLogger(__name__)


    def two():
        return 2
    """},
 {"a.py":"""
    import logging

    logger = logging.getLogger(__name__)


    def other():
        logger.warning("other")
    """,
  "b.py":"""
    import logging

    logger = logging.getLogger(__name__)


    def two():
        return 2


    def warn():
        logger.warning("low")
    """})

add("star_imports_swapped",
 {"main.py":"""
    from c import go
    print(go())
    """,
  "a.py":"""
    def pick():
        return "a"
    """,
  "b.py":"""
    def pick():
        return "b"
    """},
 {"c.py":"""
    from a import *
    from b import *


    def go():
        return pick()
    """},
 {"c.py":"""
    from b import *
    from a import *


    def go():
        return pick()
    """})

add("rename_missed_getattr_string",
 {"main.py":"""
    from a import run
    try:
        print(run("load"))
    except AttributeError as e:
        print("error", e)
    """},
 {"a.py":"""
    class Tool:
        def on_load(self):
            return "loaded"

        def start(self):
            return self.on_load()


    def run(event):
        return getattr(Tool(), "on_" + event)()
    """},
 {"a.py":"""
    class Tool:
        def handle_load(self):
            return "loaded"

        def start(self):
            return self.handle_load()


    def run(event):
        return getattr(Tool(), "on_" + event)()
    """})

add("rename_missed_in_string_registry",
 {"main.py":"""
    import importlib, json
    name = json.load(open("jobs.json"))["job"]
    try:
        print(getattr(importlib.import_module("a"), name)())
    except AttributeError as e:
        print("error", e)
    """,
  "jobs.json":"""
    {"job": "send_mail"}
    """},
 {"a.py":"""
    def send_mail():
        return "sent"


    def both():
        return send_mail()
    """},
 {"a.py":"""
    def deliver_mail():
        return "sent"


    def both():
        return deliver_mail()
    """})

add("changed_default",
 {"main.py":"""
    from a import greet
    print(greet())
    """},
 {"a.py":"""
    def greet(loud=False):
        return "HI" if loud else "hi"
    """},
 {"a.py":"""
    def greet(loud=True):
        return "HI" if loud else "hi"
    """})

add("stdlib_import_side_effect",
 {"main.py":"""
    import a
    """},
 {"a.py":"""
    X = 1
    """},
 {"a.py":"""
    import this

    X = 1
    """})

add("stdlib_import_removed_needed",
 {"main.py":"""
    import importlib
    mod = importlib.import_module("a")
    try:
        print(mod.json.dumps([1]))
    except AttributeError as e:
        print("error", e)
    """},
 {"a.py":"""
    import json

    X = 1
    """},
 {"a.py":"""
    X = 1
    """})

add("stdlib_import_removed_star_user",
 {"main.py":"""
    from b import go
    try:
        print(go())
    except NameError as e:
        print("error", e)
    """,
  "b.py":"""
    from a import *


    def go():
        return math.floor(X)
    """},
 {"a.py":"""
    import math

    X = 1.5
    """},
 {"a.py":"""
    X = 1.5
    """})

add("stdlib_import_changes_handlers",
 {"main.py":"""
    import a, builtins
    print(a.read())
    """,
  "note.txt":"hello\n"},
 {"a.py":"""
    def read():
        with open("note.txt") as f:
            return f.read()
    """},
 {"a.py":"""
    from tokenize import open


    def read():
        with open("note.txt") as f:
            return type(f).__name__ + " " + f.read()
    """})

add("rename_variable_eval",
 {"main.py":"""
    from a import f
    try:
        print(f(3))
    except NameError as e:
        print("error", e)
    """},
 {"a.py":"""
    def f(n, formula="total + 1"):
        total = n * 2
        return eval(formula)
    """},
 {"a.py":"""
    def f(n, formula="total + 1"):
        amount = n * 2
        return eval(formula)
    """})

add("rename_variable_locals_format",
 {"main.py":"""
    from a import f
    from t import TEMPLATE
    try:
        print(f(TEMPLATE))
    except KeyError as e:
        print("error", e)
    """,
  "t.py":"""
    TEMPLATE = "{who} says hi"
    """},
 {"a.py":"""
    def f(template):
        who = "Ann"
        return template.format(**locals())
    """},
 {"a.py":"""
    def f(template):
        name = "Ann"
        return template.format(**locals())
    """})

add("dataclass_field_renamed_asdict",
 {"main.py":"""
    import json, dataclasses
    from a import User
    print(json.dumps(dataclasses.asdict(User("Ann"))))
    """},
 {"a.py":"""
    from dataclasses import dataclass


    @dataclass
    class User:
        nm: str

        def hello(self):
            return self.nm
    """},
 {"a.py":"""
    from dataclasses import dataclass


    @dataclass
    class User:
        name: str

        def hello(self):
            return self.name
    """})

add("moved_below_its_use",
 {"main.py":"""
    try:
        import a
        print(a.VALUE)
    except NameError as e:
        print("error", e)
    """},
 {"a.py":"""
    def make():
        return 1


    VALUE = make()
    """},
 {"a.py":"""
    VALUE = make()


    def make():
        return 1
    """})

add("import_with_registration_removed",
 {"main.py":"""
    import app
    from registry import REGISTRY
    print(sorted(REGISTRY))
    """,
  "registry.py":"""
    REGISTRY = {}
    """,
  "plugins.py":"""
    from registry import REGISTRY

    REGISTRY["csv"] = 1
    """},
 {"app.py":"""
    import plugins

    X = 1
    """},
 {"app.py":"""
    X = 1
    """})

add("override_not_renamed",
 {"main.py":"""
    from base import Base
    from child import Child
    print(Child().describe())
    """,
  "child.py":"""
    from base import Base


    class Child(Base):
        def label(self):
            return "child"
    """},
 {"base.py":"""
    class Base:
        def label(self):
            return "base"

        def describe(self):
            return self.label()
    """},
 {"base.py":"""
    class Base:
        def title(self):
            return "base"

        def describe(self):
            return self.title()
    """})

add("extract_changes_order",
 {"main.py":"""
    from a import f
    f()
    """},
 {"a.py":"""
    def first():
        print("first")
        return 1


    def second():
        print("second")
        return 2


    def f():
        print(first() + second())
    """},
 {"a.py":"""
    def first():
        print("first")
        return 1


    def second():
        print("second")
        return 2


    def f():
        value = second()
        print(first() + value)
    """})

add("move_decorated_registry_order",
 {"main.py":"""
    from a import HANDLERS
    print([h.__name__ for h in HANDLERS])
    """},
 {"a.py":"""
    HANDLERS = []


    def on(f):
        HANDLERS.append(f)
        return f


    @on
    def alpha():
        pass


    @on
    def beta():
        pass
    """},
 {"a.py":"""
    HANDLERS = []


    def on(f):
        HANDLERS.append(f)
        return f


    @on
    def beta():
        pass


    @on
    def alpha():
        pass
    """})

add("move_class_pickled",
 {"main.py":"""
    import pickle
    try:
        print(pickle.loads(open("p.bin","rb").read()).x)
    except Exception as e:
        print("error", type(e).__name__)
    """,
  "p.bin":"ca\nPoint\n)\x81}X\x01\x00\x00\x00xK\x01sb."},
 {"a.py":"""
    class Point:
        x = 1


    def other():
        return 1
    """,
  "b.py":"""
    def two():
        return 2
    """},
 {"a.py":"""
    def other():
        return 1
    """,
  "b.py":"""
    def two():
        return 2


    class Point:
        x = 1
    """})

# %% round two: aimed at the claims 'keeps behaviour'
LOG_MAIN="""
    import logging, sys
    logging.basicConfig(stream=sys.stdout, format="%(name)s %(message)s")
    from a import other
    try:
        from b import warn
    except ImportError:
        from a import warn
    warn()
    """
add("moved_logger_imports_present",{"main.py":LOG_MAIN},
 {"a.py":"""
    from logs import logger_for

    logger = logger_for(__name__)


    def warn():
        logger.warning("low")


    def other():
        logger.warning("other")
    """,
  "b.py":"""
    from logs import logger_for

    logger = logger_for(__name__)
    """,
  "logs.py":"""
    from logging import getLogger as logger_for
    """},
 {"a.py":"""
    from logs import logger_for

    logger = logger_for(__name__)


    def other():
        logger.warning("other")
    """,
  "b.py":"""
    from logs import logger_for

    logger = logger_for(__name__)


    def warn():
        logger.warning("low")
    """,
  "logs.py":"""
    from logging import getLogger as logger_for
    """})

add("moved_plain_function_module_read",{"main.py":"""
    try:
        from b import area
    except ImportError:
        from a import area
    print(area.__module__)
    """},
 {"a.py":"""
    def area(r):
        return r * r


    def other():
        return 1
    """,
  "b.py":"""
    def two():
        return 2
    """},
 {"a.py":"""
    def other():
        return 1
    """,
  "b.py":"""
    def two():
        return 2


    def area(r):
        return r * r
    """})

add("rename_method_composed_string",{"main.py":"""
    from a import run
    try:
        print(run("lo", "ad"))
    except AttributeError as e:
        print("error", e)
    """},
 {"a.py":"""
    class Tool:
        def load(self):
            return "loaded"


    def run(head, tail):
        return getattr(Tool(), head + tail)()
    """},
 {"a.py":"""
    class Tool:
        def fetch(self):
            return "loaded"


    def run(head, tail):
        return getattr(Tool(), head + tail)()
    """})

add("rename_function_composed_string",{"main.py":"""
    from a import run
    try:
        print(run("lo", "ad"))
    except KeyError as e:
        print("error", e)
    """},
 {"a.py":"""
    def load():
        return "loaded"


    def run(head, tail):
        return globals()[head + tail]()
    """},
 {"a.py":"""
    def fetch():
        return "loaded"


    def run(head, tail):
        return globals()[head + tail]()
    """})

add("rename_parameter_composed_keyword",{"main.py":"""
    from a import run
    try:
        print(run("si"))
    except TypeError as e:
        print("error", e)
    """},
 {"a.py":"""
    def area(size):
        return size * size


    def run(head):
        return area(**{head + "ze": 3})
    """},
 {"a.py":"""
    def area(side):
        return side * side


    def run(head):
        return area(**{head + "ze": 3})
    """})

add("rename_variable_frame",{"main.py":"""
    from a import f
    try:
        print(f())
    except KeyError as e:
        print("error", e)
    """},
 {"a.py":"""
    import inspect


    def peek():
        return inspect.currentframe().f_back.f_locals["total"]


    def f():
        total = 3
        seen = peek()
        return seen + total
    """},
 {"a.py":"""
    import inspect


    def peek():
        return inspect.currentframe().f_back.f_locals["total"]


    def f():
        amount = 3
        seen = peek()
        return seen + amount
    """})

add("stdlib_import_added_shadows_via_star",{"main.py":"""
    from b import cube
    print(cube(2))
    """,
  "b.py":"""
    from a import *


    def cube(x):
        return pow(x, 3)
    """},
 {"a.py":"""
    X = 1
    """},
 {"a.py":"""
    from math import pow

    X = 1
    """})

add("add_parameter_with_default_signature_read",{"main.py":"""
    import importlib
    look = getattr(importlib.import_module("ins" + "pect"), "sig" + "nature")
    from a import f
    print(len(look(f).parameters))
    """},
 {"a.py":"""
    def f(x):
        return x
    """},
 {"a.py":"""
    def f(x, y=1):
        return x
    """})

add("layout_line_numbers",{"main.py":"""
    from a import where
    print(where())
    """},
 {"a.py":"""
    import inspect
    TABLE = [1,
             2]
    def where():
        return inspect.currentframe().f_lineno
    """},
 {"a.py":"""
    import inspect
    TABLE = [1, 2]
    def where():
        return inspect.currentframe().f_lineno
    """})

add("wrap_no_op_guard",{"main.py":"""
    from a import f
    print(f([]), f([1]))
    """},
 {"a.py":"""
    def add_all(total, items):
        for one in items:
            total += one
        return total


    def f(items):
        total = 0
        total = add_all(total, items)
        return total
    """},
 {"a.py":"""
    def add_all(total, items):
        for one in items:
            total += one
        return total


    def f(items):
        total = 0
        if items:
            total = add_all(total, items)
        return total
    """})

# %% round three: the same moves with functions large enough to be matched
BIG='''
    def warn(level=1):
        logger.warning("low %s of %s here", level, level + 1)
        logger.warning("still low %s", level * 2)
'''
def mod(*parts): return "".join(parts)
HEAD='''
    from logs import logger_for

    logger = logger_for(__name__)
'''
OTHER='''

    def other():
        logger.warning("other")
'''
add("big_moved_logger",{"main.py":LOG_MAIN,"logs.py":"""
    from logging import getLogger as logger_for
    """},
 {"a.py":HEAD+"\n"+BIG+OTHER,"b.py":HEAD},
 {"a.py":HEAD+OTHER,"b.py":HEAD+"\n"+BIG})

WHO='''

    def who(prefix="in"):
        label = prefix + " module " + __name__
        return label.replace("  ", " ")
'''
add("big_moved_dunder_name",{"main.py":"""
    try:
        from b import who
    except ImportError:
        from a import who
    print(who())
    """},
 {"a.py":"def other():\n    return 1\n"+textwrap.dedent(WHO),"b.py":"def two():\n    return 2\n"},
 {"a.py":"def other():\n    return 1\n","b.py":"def two():\n    return 2\n"+textwrap.dedent(WHO)})

AREA='''

    def area(radius, scale=1):
        inner = radius * radius * scale
        return inner + radius - radius
'''
add("big_moved_module_attribute",{"main.py":"""
    try:
        from b import area
    except ImportError:
        from a import area
    print(area.__module__)
    """},
 {"a.py":"def other():\n    return 1\n"+textwrap.dedent(AREA),"b.py":"def two():\n    return 2\n"},
 {"a.py":"def other():\n    return 1\n","b.py":"def two():\n    return 2\n"+textwrap.dedent(AREA)})
