"""
Covers what a forecast is read from: a commit's files, the changes before it and the
plans, on a scratch repository.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import pytest

from basstler.locations import ProjectLocation
from basstler.plan.collision_forecast.change_forecast import (
    ChangeForecaster,
    WorkDescription,
)
from basstler.text_file import TextFile
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.scratch_repository import ScratchRepository

MODEL = PurePosixPath("packages/plan/model.py")
PAGE = PurePosixPath("packages/site/page.py")
PAGE_STYLE = PurePosixPath("packages/site/page.css")
OLD_PAGE = PurePosixPath("site/page.py")


@dataclass(frozen=True, kw_only=True)
class SmallHistory:
    """
    A repository whose main branch took in a few changes.
    """

    repository: ScratchRepository
    """
    The repository.
    """

    def land(
        self, *paths: PurePosixPath, branch: str, title: str, content: str = "x = 1\n"
    ) -> None:
        """
        :param paths: The files the change writes.
        :param branch: The branch merged.
        :param title: The pull request's title.
        :param content: What it adds to each file.
        """
        git = self.repository.git
        git.run("checkout", "-q", "-b", branch)
        for path in paths:
            written = self.repository.project_root / path
            before = TextFile(path=written).read() if written.exists() else ""
            self.repository.write(relative_path=path, content=before + content)
        self.repository.commit_everything(message=title)
        git.run("checkout", "-q", "main")
        git.run(
            "merge",
            "-q",
            "--no-ff",
            branch,
            "-m",
            f"Merge pull request #1 from owner/{branch}",
            "-m",
            title,
        )

    def forecaster(self) -> ChangeForecaster:
        """
        :return: A forecaster reading the present state.
        """
        return ChangeForecaster.at(
            main_commit=self.repository.git.commit_at(reference="main"),
            notes_commit=self.repository.git.commit_at(reference="notes"),
            git=self.repository.git,
        )


@pytest.fixture
def small_history(tmp_path: Path) -> SmallHistory:
    """
    A model, and a page that was moved into its package since, each landed from a branch
    of a plan of its own.
    """
    repository = ScratchRepository.create(parent_directory=tmp_path)
    git = repository.git
    git.run("checkout", "-q", "-b", "main")
    repository.write(relative_path="README.md", content="start\n")
    repository.commit_everything(message="Start")
    history = SmallHistory(repository=repository)
    history.land(
        MODEL,
        branch="claude/model",
        title="Read the manifest",
        content=TextFile(path=DatasetLocation.COLLISION_FORECAST_MODULE).read(),
    )
    history.land(OLD_PAGE, branch="claude/page", title="Render the overview page")
    (repository.project_root / PAGE.parent).mkdir(parents=True)
    git.run("mv", OLD_PAGE.as_posix(), PAGE.as_posix())
    repository.commit_everything(message="Move the page")
    git.run("checkout", "-q", "-b", "notes")
    repository.write(
        relative_path=ProjectLocation.PLAN_BRANCH_INDEX,
        content="claude/model\tmodels\nclaude/page\tpages\n",
    )
    repository.commit_everything(message="Index")
    git.run("checkout", "-q", "main")
    return history


def describe(text: str, *, plan_identifier: str = "other") -> WorkDescription:
    """
    :param text: What is written about the work.
    :param plan_identifier: Its plan.
    :return: The work.
    """
    return WorkDescription(label="work", plan_identifier=plan_identifier, text=text)


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("Give PlanItem a size", {MODEL}),
        ("Give PlanItem.size a unit", {MODEL}),
        ("Split plan/model.py", {MODEL}),
        ("Split packages/plan/model.py", {MODEL}),
        ("Split other/model.py", {MODEL}),
        ("Sort the items by size", set()),
        ("Split nothing_like_it.py", set()),
    ],
)
def test_a_description_names_files_by_path_and_by_what_they_define(
    small_history, text, named
):
    """
    Paths, parts of paths, definitions and their attributes lead to their file.
    """
    signs = small_history.forecaster().signs(work=describe(text))

    assert set(signs.named) == named


def test_a_similar_change_points_to_its_file_where_it_is_now(small_history):
    """
    A file moved since the similar change is found under its new path.
    """
    signs = small_history.forecaster().signs(
        work=describe("Render the overview faster")
    )

    assert max(signs.similar, key=signs.similar.get) == PAGE


def test_the_plans_earlier_changes_point_to_their_files(small_history):
    """
    A landed branch counts for the plan the index once named it under.
    """
    signs = small_history.forecaster().signs(
        work=describe("Anything", plan_identifier="models")
    )

    assert signs.same_plan == {MODEL: 1.0}


def test_files_changed_together_with_a_named_one_are_pointed_to(small_history):
    """
    A file changed in one of two changes of the named file counts half.
    """
    small_history.land(MODEL, PAGE_STYLE, branch="claude/both", title="Colour items")

    signs = small_history.forecaster().signs(work=describe("Give PlanItem a size"))

    assert signs.changed_with_named == {MODEL: 1.0, PAGE_STYLE: 0.5}


def test_a_forecast_knows_nothing_later_than_its_commits(small_history):
    """
    A change landed afterwards leaves a forecast from the earlier commit as it was.
    """
    forecaster = small_history.forecaster()
    before = forecaster.signs(work=describe("Give PlanItem a size"))
    main_commit = small_history.repository.git.commit_at(reference="main")
    small_history.land(MODEL, PAGE_STYLE, branch="claude/both", title="Colour items")

    after = ChangeForecaster.at(
        main_commit=main_commit,
        notes_commit=small_history.repository.git.commit_at(reference="notes"),
        git=small_history.repository.git,
    ).signs(work=describe("Give PlanItem a size"))

    assert after == before
