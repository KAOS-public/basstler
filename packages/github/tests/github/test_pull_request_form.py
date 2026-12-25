"""
GitHub's pull request form, filled in from its address.
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

from basstler.git.branch import Branch
from basstler.github.pull_request_form import PullRequestForm, PullRequestFormParameter
from basstler.github.repository import Repository

# %% the filled-in form

REPOSITORY = Repository(owner="an-owner", name="a-project")
"""
The repository the form opens a pull request on.
"""

FORM = PullRequestForm(
    base=Branch(repository=REPOSITORY, name="main"),
    head=Branch(repository=REPOSITORY, name="a-branch"),
    title="Add a workflow",
    body="It marks files viewed.",
)
"""
A form for one branch with a short title and description.
"""


def test_the_form_fills_in_the_title_and_description():
    """
    The form fills in the title and description.
    """
    query = parse_qs(urlsplit(FORM.link.url).query)
    assert (
        query[PullRequestFormParameter.TITLE],
        query[PullRequestFormParameter.BODY],
    ) == ([FORM.title], [FORM.body])


def test_the_form_compares_the_branch_with_its_base():
    """
    The form compares the branch with its base.
    """
    assert FORM.link.url.startswith(f"{FORM.compare_url}?")


def test_a_branch_on_a_fork_is_compared_under_its_owner():
    """
    A branch on a fork is compared under its owner.
    """
    fork = Repository(owner="a-forker", name=REPOSITORY.name)
    form = PullRequestForm(
        base=FORM.base,
        head=Branch(repository=fork, name=FORM.head.name),
        title=FORM.title,
        body=FORM.body,
    )
    assert form.link.url.startswith(
        f"{REPOSITORY.compare_url(base=FORM.base, head=form.head)}?"
    )


# %% shortening the description


def test_a_shortened_description_keeps_every_character_that_fits():
    """
    The body's characters encode to different lengths, so the cut is where one more
    character would push the URL over the limit.
    """
    form = PullRequestForm(
        base=FORM.base,
        head=FORM.head,
        title=FORM.title,
        body="a é ✓ " * PullRequestForm.url_character_limit,
    )
    kept = parse_qs(urlsplit(form.link.url).query)[PullRequestFormParameter.BODY][0]
    kept = kept.removesuffix(PullRequestForm.truncation_marker)
    one_more = PullRequestForm(
        base=form.base,
        head=form.head,
        title=form.title,
        body=form.body[: len(kept) + 1] + PullRequestForm.truncation_marker,
    )
    assert len(form.link.url) <= PullRequestForm.url_character_limit < len(one_more.url)
