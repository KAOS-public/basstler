"""
Whether a test run can trace the programs it starts with ``strace``.
"""

from __future__ import annotations

import shutil

from basstler.text_file import TextFile

from basstler_testing.constants.paths import SystemFile

# %% the tracer following this process

TRACER_FIELD = "TracerPid:"
"""
The field of a process's status naming the process tracing it.
"""

NO_TRACER = "0"
"""
What :data:`TRACER_FIELD` holds for a process no tracer follows.
"""


def traced() -> bool:
    """
    :return: Whether a tracer follows this process, which keeps it from starting one.
    """
    status = TextFile(path=SystemFile.PROCESS_STATUS.value).read().splitlines()
    (tracer,) = (line for line in status if line.startswith(TRACER_FIELD))
    return tracer.removeprefix(TRACER_FIELD).strip() != NO_TRACER


CANNOT_TRACE = (
    shutil.which("strace") is None
    or not SystemFile.PROCESS_STATUS.value.exists()
    or traced()
)
"""
Whether this run cannot start a tracer: none is installed, the system shows no process
status, or this run is traced already.
"""
