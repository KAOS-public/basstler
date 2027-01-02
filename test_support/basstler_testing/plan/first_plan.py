"""
The dataset's first plan and the pull requests its items name, which the site's tests
look up.
"""

from __future__ import annotations

from http import HTTPStatus

import yaml

from basstler.github.pull_request_record import PullRequestField
from basstler.github.repository import PullRequestReference, Repository
from basstler.plan.model import PlanDocument
from basstler.plan.structure import Plan
from basstler.text_file import TextFile

from basstler_testing.constants.site import SitePlan
from basstler_testing.github.pull_request_api import (
    api_pull_request,
    details_of,
    listing_path,
)
from basstler_testing.github.recorded_client import RecordedGitHubClient

# %% the first plan and its pull requests

FIRST_PLAN = Plan.from_mapping(
    data=yaml.safe_load(
        TextFile(path=SitePlan.FIRST.directory / PlanDocument.MANIFEST).read()
    )
)
"""
The dataset's first plan, whose items' pull requests and tracking issue the tests look
up.
"""

PLAN_REPOSITORY = Repository.parse(text=FIRST_PLAN.default_repository)
"""
The repository the first plan's items are opened on unless they name another.
"""

MERGED_PULL_REQUEST, OPEN_PULL_REQUEST, ELSEWHERE_PULL_REQUEST = (
    PullRequestReference(
        repository=Repository.parse(
            text=item.repository or FIRST_PLAN.default_repository
        ),
        number=item.pull_request_number,
    )
    for item in FIRST_PLAN.items
)
"""
The first plan's pull requests, in item order: a merged one, an open one, and one on a
repository other than the plan's default.
"""

# %% GitHub, where the item in another repository cannot be read


def client_refused_the_other_repository(
    refusal: HTTPStatus = HTTPStatus.NOT_FOUND,
) -> RecordedGitHubClient:
    """
    :param refusal: The status every other read is refused with.
    :return: A client that reads the first plan's default repository, its pull requests
        and its tracking issue.
    """
    return RecordedGitHubClient(
        responses={
            **details_of(PLAN_REPOSITORY),
            f"/{PLAN_REPOSITORY.issue_path(number=FIRST_PLAN.tracking_issue)}": {
                PullRequestField.HTML_URL.key: PLAN_REPOSITORY.issue_url(
                    number=FIRST_PLAN.tracking_issue
                )
            },
        },
        pages={
            listing_path(PLAN_REPOSITORY): [
                [
                    api_pull_request(reference)
                    for reference in (MERGED_PULL_REQUEST, OPEN_PULL_REQUEST)
                ]
            ]
        },
        refusal=refusal,
    )
