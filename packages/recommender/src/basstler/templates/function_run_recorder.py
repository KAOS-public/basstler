"""
Records which of a project's functions every Python process runs.

Copied as ``sitecustomize.py`` into a directory on ``PYTHONPATH``, so each process imports
it at its start; it imports nothing of basstler, which a process may not have installed.
"""

from __future__ import annotations

import os
import sys
import types

# %% the record

RECORD_DIRECTORY = os.environ.get("BASSTLER_FUNCTION_RUNS", "")
"""
The directory the record of each process is written to; nothing is recorded without it.
"""

PROJECT_ROOT = os.environ.get("BASSTLER_FUNCTION_RUNS_ROOT", "")
"""
The directory whose functions are recorded.
"""

RECORDED = set[types.CodeType]()
"""
The functions this process has recorded, which stay recorded in a process it forks.
"""


def record_function(code: types.CodeType, instruction_offset: int) -> object:
    """
    Write one line for a function of the project the first time it runs, at once, as a
    process may end without running its exit handlers.

    :param code: The function that starts.
    :param instruction_offset: Where in it, which is not used.
    :return: What tells Python not to report the function again.
    """
    if code.co_filename.startswith(PROJECT_ROOT) and code not in RECORDED:
        RECORDED.add(code)
        path = code.co_filename.removeprefix(PROJECT_ROOT).lstrip(os.sep)
        line = f"{path.replace(os.sep, '/')}\t{code.co_qualname}\n"
        record = os.open(
            os.path.join(RECORD_DIRECTORY, f"{os.getpid()}.tsv"),
            os.O_WRONLY | os.O_APPEND | os.O_CREAT,
        )
        os.write(record, line.encode("utf-8"))
        os.close(record)
    return sys.monitoring.DISABLE


if __name__ == "sitecustomize" and RECORD_DIRECTORY:
    monitoring = sys.monitoring
    monitoring.use_tool_id(monitoring.PROFILER_ID, "basstler function runs")
    monitoring.register_callback(
        monitoring.PROFILER_ID, monitoring.events.PY_START, record_function
    )
    monitoring.set_events(monitoring.PROFILER_ID, monitoring.events.PY_START)
