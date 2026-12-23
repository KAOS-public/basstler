"""
The recordings the tests of the behaviour diff compare.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any

import pytest

from basstler.behaviour_diff import probe
from basstler.behaviour_diff.functions import (
    ComparedFunction,
    FunctionComparison,
)
from basstler.behaviour_diff.probe.settings import ProbeFile, ProbeSettings
from basstler.behaviour_diff.runs import Recording
from basstler.git.commit_range import FileVersions
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation

# %% the sample's functions

SAMPLE = PurePosixPath("packages/sample/src/sample.py")
"""
Where the compared commits hold the sample module.
"""


@pytest.fixture
def sample_functions() -> dict[str, ComparedFunction]:
    """
    The functions of the sample whose text differs, by qualified name.
    """
    sides = (
        TextFile(path=DatasetLocation.BEHAVIOUR_DIFF.value / side / SAMPLE.name).read()
        for side in ("before", "after")
    )
    base_text, head_text = sides
    file = FileVersions(path=SAMPLE, base_text=base_text, head_text=head_text)
    return {
        function.head.qualified_name: function
        for function in FunctionComparison(files=(file,)).functions()
    }


# %% running the sample

type Replay = Callable[..., tuple[Recording, list[Any]]]
"""
Calls one function of a side of the sample with arguments given as JSON data.
"""


@pytest.fixture
def replay_sample(tmp_path: Path) -> Replay:
    """
    Calls a function of the sample in a process of its own.
    """
    runs = iter(range(100))

    def replay(
        side: str,
        function: str,
        *inputs: dict[str, Any],
        makes_inputs: bool = False,
        recorded: str = "",
    ) -> tuple[Recording, list[Any]]:
        """
        Call the function once for each input.

        :param recorded: The function whose calls are recorded, the called one when empty.
        """
        directory = tmp_path / f"run{next(runs)}"
        directory.mkdir()
        source = DatasetLocation.BEHAVIOUR_DIFF.value / side
        name = f"{SAMPLE.as_posix()}::{function}"
        watched = recorded or function
        ProbeSettings(
            root=source.as_posix(),
            functions={
                f"{SAMPLE.name}::{watched}": f"{SAMPLE.as_posix()}::{watched}"
            },
        ).write(directory)
        TextFile(path=directory / ProbeFile.REPLAY).write(
            text=json.dumps(
                [
                    {
                        "key": name,
                        "name": f"sample:{function}",
                        "inputs": list(inputs),
                        "makes_inputs": makes_inputs,
                    }
                ]
            )
        )
        subprocess.run(
            (sys.executable, "-m", f"{probe.__name__}.replay", directory.as_posix()),
            env={**os.environ, "PYTHONPATH": source.as_posix()},
            cwd=directory,
            check=True,
        )
        answers = json.loads(TextFile(path=directory / ProbeFile.MADE_UP).read())
        recording = Recording(
            directories=(directory,), places=((directory.as_posix(), "<run>"),)
        )
        return recording, answers[name]

    return replay
