"""
Builds the folder and the container each reader works in, holding only what its arm may
see.

Usage: ``python -m wrong_fixes.prepare_runs plan`` once, then ``python -m
wrong_fixes.prepare_runs <working directory> <arm>...``
"""

from __future__ import annotations

import random
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from basstler.directory_tree import DirectoryTree
from basstler.text_file import TextFile
from wrong_fixes.container import CodeState, Container
from wrong_fixes.models import Arm, Case, DataFile, Run

# %% planning the runs


@dataclass(frozen=True, kw_only=True)
class RunPlan:
    """
    Gives every case one run in every arm, under names that say nothing of either.
    """

    seed: int = 20261225
    """
    The seed the names and the order come from.
    """

    def runs(self) -> list[Run]:
        """
        :return: Every run, in the order they are started.
        """
        generator = random.Random(self.seed)
        runs = [
            Run(
                run_name=f"run-{generator.getrandbits(32):08x}",
                case_name=case.case_name,
                arm=arm,
            )
            for case in DataFile.CASES.read()
            for arm in Arm
        ]
        generator.shuffle(runs)
        return runs


# %% building one reader's folder


@dataclass(frozen=True, kw_only=True)
class RunFolder:
    """
    What one reader is given.
    """

    run: Run
    """
    The run it is for.
    """

    case: Case
    """
    The case the run is about.
    """

    working_directory: Path
    """
    The directory the folders of all runs are under.
    """

    @property
    def directory(self) -> Path:
        """
        The reader's folder.
        """
        return self.working_directory / self.run.run_name

    @property
    def shown_files(self) -> dict[str, Path]:
        """
        The case's files the reader sees, by the name it sees them under.
        """
        problem = {"problem.md": self.case.problem_file}
        if self.run.arm is Arm.CONDITION:
            return problem
        if self.run.arm is Arm.PERFECT_CONDITION:
            return problem | {
                "project_fix.diff": self.case.project_fix_file,
                "project_tests.diff": self.case.project_tests_file,
            }
        return problem | {"fix.diff": self.case.fix_file}

    def build(self) -> None:
        """
        Write the folder and, unless the arm only reads, start the reader's container.
        """
        self.directory.mkdir(parents=True)
        container = Container(image=self.case.image, container_name=self.run.run_name)
        container.start()
        container.copy_repository_out(target=self.directory / "repository")
        DirectoryTree(root=self.directory / "repository" / ".git").remove()
        for name, source in self.shown_files.items():
            shutil.copyfile(source, self.directory / name)
        instructions = TextFile(path=self.run.arm.prompt_file).read()
        TextFile(path=self.directory / "TASK.md").write(
            text=instructions.replace("{container}", self.run.run_name)
        )
        if self.run.arm is Arm.INFORMED_JUDGE:
            self.add_condition()
        if self.run.arm is Arm.READING_JUDGE:
            container.remove()
            return
        if self.run.arm is Arm.PERFECT_CONDITION:
            container.record_state(
                state=CodeState.AFTER, change=self.case.project_fix_file
            )
            container.switch(state=CodeState.BEFORE)
        elif self.run.arm is not Arm.CONDITION:
            container.record_state(state=CodeState.AFTER, change=self.case.fix_file)

    def add_condition(self) -> None:
        """
        Copy in the condition the case's reader wrote and what the program found.
        """
        (condition_run,) = [
            run
            for run in DataFile.RUNS.read()
            if run.case_name == self.case.case_name and run.arm is Arm.CONDITION
        ]
        shutil.copyfile(condition_run.condition_file, self.directory / "condition.py")
        for name in ("condition.md", "condition_result.json"):
            shutil.copyfile(condition_run.directory / name, self.directory / name)


# %% the command

if __name__ == "__main__":
    if sys.argv[1] == "plan":
        DataFile.RUNS.write(records=RunPlan().runs())
        sys.exit()
    cases = {case.case_name: case for case in DataFile.CASES.read()}
    for run in DataFile.RUNS.read():
        if run.arm in sys.argv[2:]:
            RunFolder(
                run=run,
                case=cases[run.case_name],
                working_directory=Path(sys.argv[1]),
            ).build()
            print(run.run_name, flush=True)
