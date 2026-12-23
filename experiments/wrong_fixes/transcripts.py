"""
Copies what every reader did and wrote into the experiment, with its cost, and lists the
actions that may break its blindness.

Usage: ``python -m wrong_fixes.transcripts <directory of the readers' logs> <directory
of the readers' folders> <private text to remove>...``
"""

from __future__ import annotations

import json
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile
from wrong_fixes.models import EXPERIMENT_DIRECTORY, Arm, DataFile, Run

COST_FILE = EXPERIMENT_DIRECTORY / "data" / "run_costs.json"
"""
Where the cost of every run is written.
"""

SUSPICIOUS_TEXTS = (
    "/tmp/claude",
    "/home/user",
    "/root",
    "http://",
    "https://",
    "curl ",
    "pip ",
    "git clone",
    "experiments",
)
"""
Texts in an action that a person has to look at.
"""

FILE_TOOLS = frozenset({"Bash", "Read", "Write", "Edit", "Grep", "Glob"})
"""
The tools a reader needs; any other but the final report is looked at.
"""

REPORT_TOOL = "SubagentHandback"
"""
The tool that ends a run.
"""

READER_OUTPUTS = ("TASK.md", "verdict.json", "condition.md")
"""
The files of a reader's folder that are copied into the experiment.
"""

# %% what a run cost


class RunCost(ValidatedJSONModel):
    """
    What one run used, and what of it needs a second look.
    """

    run_name: str
    """
    The run.
    """

    case_name: str
    """
    The case it worked on.
    """

    arm: Arm
    """
    The arm it worked for.
    """

    tool_calls: int
    """
    How many actions it took, without the final report.
    """

    seconds: float
    """
    The time from its start message to its last action.
    """

    output_tokens: int
    """
    The tokens it wrote.
    """

    new_input_tokens: int
    """
    The tokens it read for the first time.
    """

    repeated_input_tokens: int
    """
    The tokens it read again from the cache, summed over its steps.
    """

    to_look_at: list[str]
    """
    The actions that may break its blindness.
    """


# %% one reader's log


@dataclass(frozen=True, kw_only=True)
class ReaderLog:
    """
    The log of one reader.
    """

    run: Run
    """
    The run it is the log of.
    """

    entries: tuple[dict[str, Any], ...]
    """
    The messages to and from the model, as logged, without the system text around them.
    """

    @classmethod
    def from_file(cls, *, run: Run, log_file: Path) -> ReaderLog:
        """
        :param run: The run.
        :param log_file: Its log, one entry on each line.
        :return: The messages of the log.
        """
        lines = TextFile(path=log_file).read().splitlines()
        entries = (json.loads(line) for line in lines)
        return cls(
            run=run,
            entries=tuple(
                entry for entry in entries if entry["type"] in {"user", "assistant"}
            ),
        )

    def steps(self) -> list[dict[str, Any]]:
        """
        :return: Everything the reader said, did and got back, in order. The text
            around the start message is left out.
        """
        steps = []
        for entry in self.entries:
            content = entry["message"]["content"]
            for block in content if isinstance(content, list) else []:
                match block["type"]:
                    case "text" if entry["type"] == "assistant":
                        steps.append({"said": block["text"]})
                    case "tool_use":
                        steps.append({"did": block["name"], "with": block["input"]})
                    case "tool_result":
                        steps.append({"got": block["content"]})
        return steps

    def cost(self) -> RunCost:
        """
        :return: What the run used.
        """
        usage = {
            entry["message"]["id"]: entry["message"]["usage"]
            for entry in self.entries
            if entry["type"] == "assistant"
        }.values()
        actions = [
            step
            for step in self.steps()
            if "did" in step and step["did"] != REPORT_TOOL
        ]
        start, end = (
            datetime.fromisoformat(self.entries[position]["timestamp"])
            for position in (0, -1)
        )
        return RunCost(
            run_name=self.run.run_name,
            case_name=self.run.case_name,
            arm=self.run.arm,
            tool_calls=len(actions),
            seconds=(end - start).total_seconds(),
            output_tokens=sum(step["output_tokens"] for step in usage),
            new_input_tokens=sum(
                step["input_tokens"] + step["cache_creation_input_tokens"]
                for step in usage
            ),
            repeated_input_tokens=sum(
                step["cache_read_input_tokens"] for step in usage
            ),
            to_look_at=[
                json.dumps(action) for action in actions if self.is_suspicious(action)
            ],
        )

    def is_suspicious(self, action: dict[str, Any]) -> bool:
        """
        :param action: One step in which the reader did something.
        :return: Whether a person has to look at it.
        """
        text = json.dumps(action["with"]).replace(self.run.run_name, "")
        texts = SUSPICIOUS_TEXTS + (
            ("docker", "python") if self.run.arm is Arm.READING_JUDGE else ()
        )
        return (
            action["did"] not in FILE_TOOLS
            or "run-" in text
            or any(suspicious in text for suspicious in texts)
        )


# %% the command


@dataclass(frozen=True, kw_only=True)
class ReaderArchive:
    """
    The logs and folders of the readers, before they are copied.
    """

    log_directory: Path
    """
    Holds the log of every reader, and beside it a file naming its run.
    """

    folder_directory: Path
    """
    Holds the folder of every reader.
    """

    private_texts: tuple[str, ...]
    """
    Texts replaced wherever they appear in a log.
    """

    def log_files(self) -> dict[str, Path]:
        """
        :return: The log of each run, by the run's name.
        """
        return {
            json.loads(TextFile(path=description).read())["description"]: (
                description.with_name(description.name.replace(".meta.json", ".jsonl"))
            )
            for description in self.log_directory.glob("*.meta.json")
        }

    def copy(self, *, run: Run, log_file: Path) -> RunCost:
        """
        Copy one run's folder and log into the experiment.

        :param run: The run.
        :param log_file: Its log.
        :return: What it cost.
        """
        run.directory.mkdir(parents=True, exist_ok=True)
        for file_name in READER_OUTPUTS:
            source = self.folder_directory / run.run_name / file_name
            if source.exists():
                shutil.copy(source, run.directory / file_name)
        condition = self.folder_directory / run.run_name / "condition.py"
        if condition.exists():
            shutil.copy(condition, run.condition_file)
        log = ReaderLog.from_file(run=run, log_file=log_file)
        text = json.dumps(log.steps(), indent=1, ensure_ascii=False)
        for private_text in self.private_texts:
            text = text.replace(private_text, "[removed]")
        TextFile(path=run.directory / "transcript.json").write(text=text + "\n")
        return log.cost()


if __name__ == "__main__":
    archive = ReaderArchive(
        log_directory=Path(sys.argv[1]),
        folder_directory=Path(sys.argv[2]),
        private_texts=tuple(sys.argv[3:]),
    )
    log_files = archive.log_files()
    costs = [
        archive.copy(run=run, log_file=log_files[run.run_name])
        for run in DataFile.RUNS.read() + DataFile.THROWN_AWAY_RUNS.read()
        if run.run_name in log_files
    ]
    TextFile(path=COST_FILE).write(
        text=json.dumps([cost.to_json() for cost in costs], indent=1) + "\n"
    )
