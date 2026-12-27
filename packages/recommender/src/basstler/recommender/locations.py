"""
The files and directories the recommender names.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import (
    INSTALLED_PACKAGE,
    PathEnumeration,
    ProjectFile,
    ProjectLocation,
)


class RecommenderProjectLocation(ProjectFile):
    """
    The recommender's files on the personal-notes branch.
    """

    PRIORITY_POLICY = ProjectLocation.PLANS / "_priorities.yaml"
    """
    The priority policy, kept beside the hub file on a registry's notes.

    Mirrors ``PRIORITY_POLICY_PATH`` in ``resolve-personal-notes-config.sh``.
    """


class PrivateInputFile(PathEnumeration):
    """
    The files of the owner's private folder, relative to it.
    """

    PROBLEMS = Path("problems.json")
    """
    The problems met, with each occurrence.
    """

    BENEFITS = Path("benefits.json")
    """
    How much each piece of work helps whom.
    """

    SESSION_JUDGEMENTS = Path("session-judgements.json")
    """
    What a session judged of new work nobody had judged.
    """

    CORRECTIONS = Path("corrections.json")
    """
    What a plan or issue leaves out or says wrongly.
    """

    PREFERENCES = Path("preferences.json")
    """
    What the owner wants more or less of for a while.
    """

    WORK_LOG = Path("work-log.json")
    """
    The points done for each focus area, day by day.
    """

    COMPARISONS = Path("comparisons.json")
    """
    Which of two pieces of work the owner would do first.
    """

    QUESTIONS = Path("questions.json")
    """
    The pairs of work the owner is asked to compare.
    """

    QUESTION_KEY = Path("question-key.json")
    """
    Why each pair was drawn and which orders put which side first, for scoring alone.
    """

    ISSUES = Path("issues.json")
    """
    The labels and descriptions of the open issues.
    """

    WEIGHTS = Path("weights.json")
    """
    How much each feature moves work in the benefit order.
    """

    SETTINGS = Path("settings.json")
    """
    What the owner chose of the recommender's own rules.
    """

    MORNING = Path("morning.json")
    """
    How the run that makes the owner's day looks at their work.
    """

    EXTRA_WORK = Path("extra-work.json")
    """
    The work no plan holds, such as a decision to take.
    """

    SHORT_TEXTS = Path("short-texts.json")
    """
    The few words the owner's page shows of a piece of work.
    """

    OUTSIDE_WORK = Path("outside-work.json")
    """
    The work of repositories no ranking covers.
    """

    OUTSIDE_WORK_BENEFITS = Path("outside-work-benefits.json")
    """
    How much each piece of that work helps whom.
    """

    OUTSIDE_WAITS = Path("outside-work-waiting.json")
    """
    What some of that work needs of the owner.
    """

    SNOOZED = Path("snoozed.json")
    """
    The work put off, and until when.
    """

    WAIT_READINGS = Path("wait-readings.json")
    """
    Which work the owner's sentences on what put off work waits for mean.
    """

    PAGE_ANSWERS = Path("page-answers.json")
    """
    The answers of the page that no other file holds, kept as they were given.
    """

    FINDINGS = Path("findings.json")
    """
    What was seen in how the owner works, shown to them one a week.
    """

    EFFORT = Path("effort.json")
    """
    What finished work says of the effort of open work.
    """

    PHD_PROBLEM = Path("problem.json")
    """
    The problem the owner's PhD solves, in its parts.
    """

    SERVED_PARTS = Path("serves.json")
    """
    Which work serves which part of that problem.
    """

    FINISHED_PARTS = Path("served.json")
    """
    Which finished work served that problem.
    """

    WORK_NOTES = Path("work-notes.json")
    """
    The work the owner noted that no plan and no pull request holds.
    """

    SHOWN = Path("shown.json")
    """
    What the page showed on each day.
    """

    REVIEWED_WORK = Path("reviewed-work.json")
    """
    Which open work came from which review comments of the owner.
    """

    COUNTED_NEEDS = Path("counted-needs.json")
    """
    On how many days the owner named a problem in their reviews or chats.
    """

    OBSERVATIONS = Path("observations.json")
    """
    What was last seen of each piece of work: its end, its dates and its last change.
    """

    GOALS = Path("goals.json")
    """
    What the owner wants done by a day, and the work it takes.
    """

    HELD = Path("held.json")
    """
    The work that is held until something is decided that another page follows.
    """

    COMMITMENTS = Path("commitments.json")
    """
    The work the owner gave a result and a day.
    """

    OWNER = Path("owner.json")
    """
    Which commits are the owner's, and where they write their papers.
    """

    VERDICTS = Path("verdicts.json")
    """
    The work the owner stopped, with what they learned.
    """


class PageEditionFile(PathEnumeration):
    """
    The files beside the documents of one morning's page.
    """

    MANIFEST = Path("manifest.json")
    """
    The documents in the order to copy them, each with what becomes of it.
    """


class PageExportFile(PathEnumeration):
    """
    The files beside the documents copied from the page.
    """

    STATEMENT = Path("export.json")
    """
    How many documents each collection had, and whether every one was copied.
    """


class RecommenderPromptFile(PathEnumeration):
    """
    The instructions the recommender gives a session.
    """

    JUDGE_NEW_WORK = INSTALLED_PACKAGE.shipped(
        path=Path("recommender") / "prompts" / "judge-new-work.md"
    )
    """
    How to judge whom new work helps, and how much.
    """


class RecommenderPageFile(PathEnumeration):
    """
    The web pages the recommender ships.
    """

    TRIAL = INSTALLED_PACKAGE.shipped(
        path=Path("recommender") / "trial_page" / "index.html"
    )
    """
    The first trial of the work recommender: a day's list and the answers to it.
    """
