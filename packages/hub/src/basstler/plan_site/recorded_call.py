"""
Run a command, then write how it ended to a file, for a caller that may be gone by then.

Usage::

    "${BASSTLER_PYTHON}" -m basstler.plan_site.recorded_call <record-file> \\
        <command>...
"""

from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from basstler.json_model import ValidatedJSONModel
from basstler.plan_site import detached_start
from basstler.program_call import HasCommand, ProgramCall
from basstler.text_file import TextFile

POLL_SECONDS = 0.05
"""
How long to wait between looks at whether a command has ended.
"""

# %% the record


class CallRecord(ValidatedJSONModel):
    """
    How a command ended.
    """

    exit_code: int
    """
    Its exit code.
    """

    output: str
    """
    What it wrote to standard output.
    """

    error_output: str
    """
    What it wrote to standard error.
    """


# %% the call


@dataclass(frozen=True, kw_only=True)
class RecordedCall(HasCommand):
    """
    A command whose end is written to a file.
    """

    record_path: Path
    """
    The file, which exists only once the command has ended and is whole then.
    """

    def run(self) -> None:
        """
        Run the command and write its record.
        """
        answer = self.command.run()
        record = CallRecord(
            exit_code=answer.returncode,
            output=answer.stdout,
            error_output=answer.stderr,
        )
        unfinished = TextFile(path=self.record_path.with_suffix(".unfinished"))
        unfinished.write(text=json.dumps(record.to_json()))
        unfinished.path.replace(self.record_path)

    def run_outliving_this_process(self) -> CallRecord:
        """
        Run the command where ending this process, or its whole process tree, leaves it
        running, and wait for its end.

        :return: How it ended.
        """
        ProgramCall(
            program=sys.executable,
            arguments=(
                "-m",
                detached_start.__name__,
                sys.executable,
                "-m",
                __spec__.name,
                str(self.record_path),
                *self.command.words,
            ),
        ).run().check_returncode()
        while not self.record_path.exists():
            time.sleep(POLL_SECONDS)
        return CallRecord.from_json(
            data=json.loads(TextFile(path=self.record_path).read())
        )


if __name__ == "__main__":
    record_file, *command = ProgramCall.from_command_line(
        arguments=sys.argv[1:], description=__doc__
    ).words
    RecordedCall(
        command=ProgramCall.from_words(words=command), record_path=Path(record_file)
    ).run()
