"""
Compares the checkers with their simplest rival: one plain sentence in the instructions
of the model that writes the code.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from enum import StrEnum
from pathlib import Path

from basstler.code_rules.repository_source import RepositorySource
from basstler.git.commands import GitCommandRunner
from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

from measurement import ExperimentFile, Record, measured_checkers
from sonnet import Sonnet

# %% the tasks


class Task(ValidatedJSONModel):
    """
    A small piece of code to write, which invites a violation.
    """

    identifier: str
    """
    The rule and the task's number.
    """

    rule: str
    """
    The rule it invites to break.
    """

    given: str | None
    """
    The module that is in the repository the code is written for.
    """

    is_shown: bool
    """
    Whether the writer sees that module, or only learns that it exists.
    """

    task: str
    """
    What to write.
    """


class TaskList(ValidatedJSONModel):
    """
    The tasks and the sentences.
    """

    sentences: dict[str, str]
    """
    The plain sentence for each rule.
    """

    tasks: tuple[Task, ...]
    """
    Every task.
    """


class Instructions(StrEnum):
    """
    What the writer is told beside the task.
    """

    NONE = "none"
    """
    Nothing.
    """

    PROJECT = "project"
    """
    The project's normal instructions.
    """

    PROJECT_AND_SENTENCE = "project and sentence"
    """
    The same, with the rule's plain sentence after them.
    """


class WrittenCode(Record):
    """
    What the writer answered to one task.
    """

    identifier: str
    """
    The task's.
    """

    instructions: Instructions
    """
    What the writer was told.
    """

    code: str
    """
    The module written.
    """

    violations: tuple[str, ...]
    """
    What the rule's checker says of it.
    """

    is_valid_python: bool
    """
    Whether it could be checked.
    """


# %% writing and checking


def instructions_for(*, task: Task, kind: Instructions, sentence: str) -> str:
    """
    :param sentence: The plain sentence for the task's rule.
    :return: What the writer is told beside the task.
    """
    project = TextFile(path=ExperimentFile.PROMPTS / "project-instructions.md").read()
    return {
        Instructions.NONE: "You write Python code.",
        Instructions.PROJECT: project,
        Instructions.PROJECT_AND_SENTENCE: f"{project}\n{sentence}\n",
    }[kind]


def written(*, task: Task, kind: Instructions, sentence: str) -> WrittenCode:
    """
    :param sentence: The plain sentence for the task's rule.
    :return: The writer's answer to the task, checked.
    """
    question = [task.task]
    given = ""
    if task.given is not None:
        given = TextFile(path=ExperimentFile.PROMPTS / "given" / task.given).read()
        question.append(
            f"Import what you need from `{task.given}`:\n\n{given}"
            if task.is_shown
            else f"The module joins a repository that has a module `{task.given}`."
        )
    question.append("Answer with one Python module in one code block, nothing else.")
    with tempfile.TemporaryDirectory() as directory:
        answer = Sonnet(
            directory=directory,
            system_prompt=instructions_for(task=task, kind=kind, sentence=sentence),
        ).answer(question="\n\n".join(question))
    _, _, after = answer.partition("```python\n")
    code = (after or answer).rpartition("\n```")[0] + "\n"
    with tempfile.TemporaryDirectory(prefix="written") as directory:
        root = Path(directory)
        GitCommandRunner(working_directory=root).run("init", "--quiet")
        if task.given is not None:
            TextFile(path=root / task.given).write(text=given)
        TextFile(path=root / "written.py").write(text=code)
        GitCommandRunner(working_directory=root).run("add", ".")
        checker, _ = measured_checkers()[task.rule]
        repository = RepositorySource.holding(path=root / "written.py")
        is_valid = not repository.unparsed_paths
        found = checker.violations(path=root / "written.py") if is_valid else ()
        return WrittenCode(
            identifier=task.identifier,
            instructions=kind,
            code=code,
            violations=tuple(violation.description for violation in found),
            is_valid_python=is_valid,
        )


# %% the command


def main() -> None:
    """
    Have every task written under each kind of instructions, unless it is already.
    """
    argparse.ArgumentParser(description=main.__doc__).parse_args()
    path = ExperimentFile.DATA / "rival-answers.jsonl"
    answers = WrittenCode.read_all(path=path)
    done = {(answer.identifier, answer.instructions) for answer in answers}
    tasks = TaskList.from_json(
        data=json.loads(TextFile(path=ExperimentFile.DATA / "rival-tasks.json").read())
    )
    for task in tasks.tasks:
        for kind in Instructions:
            if (task.identifier, kind) in done:
                continue
            answers.append(
                written(task=task, kind=kind, sentence=tasks.sentences[task.rule])
            )
            Record.write_all(records=answers, path=path)


if __name__ == "__main__":
    main()
