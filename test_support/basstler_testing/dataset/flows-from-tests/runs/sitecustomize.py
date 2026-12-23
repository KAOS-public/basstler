"""
Starts the recorder in every process, as the file installed in a copy does.
"""

from __future__ import annotations

from basstler.flows_from_tests.call_recorder import RECORDER

RECORDER.start()
