"""
Tests for :mod:`basstler.plan_site.recorded_call`: a command's end written to a file.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from basstler.plan_site.recorded_call import CallRecord, RecordedCall
from basstler.program_call import ProgramCall
from basstler.text_file import TextFile


def test_a_run_writes_how_its_command_ended(tmp_path: Path):
    """
    The record is all the run leaves in its directory.
    """
    call = RecordedCall(
        command=ProgramCall(program=sys.executable, arguments=("--version",)),
        record_path=tmp_path / "call.json",
    )

    call.run()

    record = CallRecord.from_json(
        data=json.loads(TextFile(path=call.record_path).read())
    )
    assert record.exit_code == 0
    assert record.output.strip().endswith(sys.version.split()[0])
    assert list(tmp_path.iterdir()) == [call.record_path]
