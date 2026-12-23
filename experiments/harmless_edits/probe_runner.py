"""
Runs one probe and records which functions of a file it executes:
``python probe_runner.py <probe> <file> <where to write the functions>``.
"""

from __future__ import annotations

import json
import runpy
import sys
from pathlib import Path
from types import FrameType

_, probe, watched, record = sys.argv
executed: set[str] = set()


def note(frame: FrameType, event: str, argument: object) -> None:
    """
    Record the function a frame runs when it is in the watched file.
    """
    if event == "call" and frame.f_code.co_filename == watched:
        executed.add(frame.f_code.co_qualname)


sys.path.pop(0)
sys.setprofile(note)
runpy.run_path(probe, run_name="__main__")
sys.setprofile(None)
Path(record).write_text(json.dumps(sorted(executed)), encoding="utf-8")
