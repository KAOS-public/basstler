"""
Tests that the skills use the review triage: which of them split a pull request's
mechanical changes out, and that every triage command a skill document gives exists.
"""

from __future__ import annotations

import shlex
from pathlib import Path

import pytest

from basstler.review_triage.command_line import review_triage_app
from basstler.review_triage.command_names import ReviewTriageCommand
from basstler_testing.constants.paths import (
    RepositoryLocation,
    SkillDirectory,
    SkillFile,
)

from .test_skill_document_sizes import reading_set
from .test_skill_documents import bash_blocks, document_identifier, skill_documents

# %% reading the triage's commands


def triage_commands(document: Path) -> list[list[str]]:
    """
    :param document: A skill document.
    :return: The words after ``basstler review-triage`` of each command in its bash
        blocks, a number standing for each placeholder.
    """
    commands = []
    for block in bash_blocks(document):
        for line in block.replace("\\\n", " ").splitlines():
            _, invocation, arguments = line.partition(
                f"basstler {ReviewTriageCommand.group} "
            )
            if invocation:
                commands.append(
                    ["1" if "<" in word else word for word in shlex.split(arguments)]
                )
    return commands


# %% the commands


@pytest.mark.parametrize(
    "document",
    [document for document in skill_documents() if triage_commands(document)],
    ids=document_identifier,
)
def test_every_triage_command_a_skill_document_gives_parses(document: Path):
    """
    The command and each of its options exist, and it lacks no argument.
    """
    for command in triage_commands(document):
        review_triage_app.parse_args(command, exit_on_error=False)


# %% the skills


@pytest.mark.parametrize(
    "skill",
    [
        SkillDirectory.PLAN_ITEM_KICKOFF,
        SkillDirectory.PULL_REQUEST_RESOLVE,
        SkillDirectory.PLAN_ITEM_RESOLVE,
    ],
    ids=lambda skill: skill.name,
)
def test_a_skill_writing_a_pull_request_splits_its_mechanical_changes_out(
    skill: SkillDirectory,
):
    """
    A session following the skill reads how to run the split.
    """
    commands = [
        command[0]
        for document in reading_set(
            RepositoryLocation.PLUGIN / skill / SkillFile.INSTRUCTIONS
        )
        for command in triage_commands(document)
    ]

    assert ReviewTriageCommand.SPLIT_MECHANICAL in commands


def test_the_review_skill_reads_the_triage_and_leaves_the_branch_alone():
    """
    A review triages the pull request and runs nothing that changes it.
    """
    instructions = (
        RepositoryLocation.PLUGIN
        / SkillDirectory.PULL_REQUEST_REVIEW
        / SkillFile.INSTRUCTIONS
    )

    assert {command[0] for command in triage_commands(instructions)} == {
        ReviewTriageCommand.REPORT
    }
