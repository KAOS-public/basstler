"""
The dataset's first plan and the pull requests its items name, which the site's tests
look up.
"""

from __future__ import annotations

import yaml

from basstler.github.repository import PullRequestReference, Repository
from basstler.plan.model import PlanDocument
from basstler.plan.structure import Plan
from basstler.text_file import TextFile

from basstler_testing.constants.site import SitePlan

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
