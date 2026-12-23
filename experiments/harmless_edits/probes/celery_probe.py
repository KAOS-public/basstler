"""
Traces celery tasks with fixed arguments and prints what comes back.
"""

from __future__ import annotations

import logging
import sys

from celery import Celery, signals
from celery.app import trace
from celery.exceptions import Ignore, Reject, Retry

logging.basicConfig(
    stream=sys.stdout, level=logging.DEBUG, format="%(levelname)s %(message)s"
)
app = Celery(
    "probe", broker="memory://", backend="cache+memory://", set_as_current=True
)
app.conf.task_store_eager_result = True
events: list[str] = []


@app.task(bind=True, name="add", max_retries=2)
def add(self, left, right=1):
    """
    Add two numbers.
    """
    return left + right


@app.task(name="fails", throws=(KeyError,))
def fails(kind):
    """
    Raise the wanted error.
    """
    raise {
        "value": ValueError("v"),
        "key": KeyError("k"),
        "ignore": Ignore(),
        "reject": Reject("r", requeue=True),
        "retry": Retry("again", ValueError("w"), 5),
    }[kind]


class Hooked(app.Task):
    """
    A task base recording its hooks.
    """

    def before_start(self, task_id, args, kwargs):
        """
        Record the call.
        """
        events.append(f"before {task_id} {args} {kwargs}")

    def on_success(self, retval, task_id, args, kwargs):
        """
        Record the call.
        """
        events.append(f"success {retval} {task_id}")

    def after_return(self, status, retval, task_id, args, kwargs, einfo):
        """
        Record the call.
        """
        events.append(f"after {status} {retval!r} {task_id}")

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """
        Record the call.
        """
        events.append(f"failure {exc!r} {task_id}")


@app.task(base=Hooked, name="hooked")
def hooked(value):
    """
    Divide by the value.
    """
    return 6 / value


for name in (
    "task_prerun",
    "task_postrun",
    "task_success",
    "task_failure",
    "task_retry",
    "task_received",
    "task_internal_error",
):

    def record(sender=None, _name=name, **named):
        """
        Record the signal.
        """
        events.append(
            f"signal {_name} {sender} {named.get('task_id')} {named.get('state')}"
        )

    getattr(signals, name).connect(record, weak=False)


def shown(label, call):
    """
    Print the result or the error of a call.
    """
    try:
        result = call()
        if hasattr(result, "retval"):
            result = (
                result.retval,
                result.info and (result.info.state, str(result.info.retval)),
            )
        print(label, repr(result)[:300])
    except BaseException as error:
        print(label, type(error).__name__, str(error)[:200])


for number, (task, args) in enumerate(
    [
        (add, (1,)),
        (add, (1, 2)),
        (add, ("a",)),
        (hooked, (2,)),
        (hooked, (0,)),
        *((fails, (kind,)) for kind in ("value", "key", "ignore", "reject", "retry")),
    ]
):
    for eager in (True, False):
        tracer = trace.build_tracer(
            task.name, task, app=app, eager=eager, propagate=False
        )
        request = {
            "id": f"id{number}",
            "is_eager": eager,
            "delivery_info": {},
            "retries": 0,
        }
        shown(f"{task.name} {eager}", lambda: tracer(f"id{number}", args, {}, request))
        shown("state", lambda: app.backend.get_state(f"id{number}"))
shown(
    "direct",
    lambda: trace.trace_task(add, "u1", (1,), {"right": 5}, request={}, app=app),
)
shown("bad", lambda: trace.trace_task(add, "u2", None, 5, request={}, app=app))
shown(
    "propagate",
    lambda: trace.build_tracer("fails", fails, app=app, propagate=True, eager=True)(
        "p", ("value",), {}, {}
    ),
)
shown(
    "custom",
    lambda: (
        trace.task_has_custom(add, "on_success"),
        trace.task_has_custom(hooked, "on_success"),
    ),
)
shown(
    "policy",
    lambda: [
        trace.get_log_policy(fails, info, error).description
        for info, error in (
            (type("I", (), {"internal": False})(), KeyError()),
            (type("I", (), {"internal": True})(), KeyError()),
            (type("I", (), {"internal": False})(), ValueError()),
            (type("I", (), {"internal": False})(), Reject()),
            (type("I", (), {"internal": False})(), Ignore()),
        )
    ],
)
shown("name", lambda: trace.get_task_name(type("R", (), {"shadow": "s"})(), "d"))
shown("name", lambda: trace.get_task_name(type("R", (), {})(), "d"))
trace.info("%(a)s", {"extra": {}, "a": 1})
shown("optimize", lambda: trace.setup_worker_optimizations(app, "host"))
shown(
    "fast",
    lambda: (
        trace.fast_trace_task(
            "add",
            "f1",
            {"id": "f1", "delivery_info": {}, "retries": 0},
            ((1, 2), {}, {}),
            "application/json",
            "utf-8",
        )
        if False
        else sorted(trace._localized[1])[:3]
    ),
)
shown("reset", lambda: trace.reset_worker_optimizations(app))
print("\n".join(events))
