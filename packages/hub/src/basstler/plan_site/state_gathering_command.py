"""
The experimental ``basstler recommender`` command looking at what became of each piece of
work.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter

from basstler.git.commit import GitCommit
from basstler.github.client import GitHubFullClient
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.remembering_client import RememberingGitHubClient
from basstler.github.repository import GitHubAddress
from basstler.github.repository_option import RepositoryArguments, RepositoryOption
from basstler.plan_site.build_progress import ProgressTeller
from basstler.plan_site.checkout_registry import CheckoutRegistry
from basstler.plan_site.work_observation.listed_work_look import ListedWorkLook
from basstler.plan_site.work_observation.state_gathering import StateGathering
from basstler.recommender.exceptions import PrivateFolderMissing
from basstler.recommender.observations import Observations
from basstler.recommender.owner_identity import MergeCredit, OwnerIdentity
from basstler.recommender.wording import CountedNoun
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

state_gathering_app = App(name="state-gathering")
"""
The command, which the ``recommender`` group mounts beside its own.
"""


@state_gathering_app.command(name="gather-state")
def gather_state(
    *,
    private_folder: Path,
    registry: RepositoryOption = None,
    landing_repository: RepositoryArguments = (),
    remote_root: str = GitHubAddress.WEB.value,
    skipped_plan_version: tuple[str, ...] = (),
    rebuild: bool = False,
    only_listed_work: bool = False,
    made_at: datetime | None = None,
    progress: Annotated[ProgressTeller | None, Parameter(parse=False)] = None,
    client: Annotated[GitHubFullClient | None, Parameter(parse=False)] = None,
) -> None:
    """
    Look at every plan of the hub, its history, the merged code and the pull requests,
    and write what became of each piece of work into the private folder.

    A source that cannot be read is named, and what was seen of it before stays. The
    repositories looked at are kept in the folder, so the next look is quick.

    :param private_folder: The folder with the owner's private inputs.
    :param registry: The repository whose notes hold the hub file, by default the
        registry the checkout's notes name.
    :param landing_repository: Each repository the work of its forks ends up in; other
        repositories' work ends up on their own default branch.
    :param remote_root: Where repositories are fetched from: GitHub, or a directory
        standing in for it.
    :param skipped_plan_version: Each commit, by its full hash, whose saved plans are
        left out, such as one that saved a broken file.
    :param rebuild: Whether to leave the observations written before unread, such as
        when their file is broken.
    :param only_listed_work: Whether to look only at the work of the owner's lists that
        is not over and at the work of no plan the page showed last, and leave
        everything else as the last look saw it.
    :param made_at: The moment of the look, by default now.
    :param progress: What tells how far the look is, ``None`` to tell nobody.
    :param client: What reads GitHub, ``None`` for a client of its own.
    :raises PrivateFolderMissing: If there is no private folder.
    :raises pydantic.ValidationError: If the observations written before are broken and
        *rebuild* is not given.
    :raises yaml.YAMLError: If a saved plan that is not skipped is no YAML.
    :raises NoRegistryNamed: If no registry is given and the checkout's notes name none.
    :raises RegistryUnreadableError: If the registry was never read.
    :raises RegistryFileMissing: If the registry's notes lack the hub file.
    """
    if not private_folder.is_dir():
        raise PrivateFolderMissing(folder=private_folder)
    owner = OwnerIdentity.read_from(folder=private_folder)
    if not owner.is_known:
        logger.warning(
            f"{owner.file_name} names no commit_emails or commit_names, so nobody knows "
            "which merged pull requests are yours: those no plan holds are not counted"
        )
    progress = progress or ProgressTeller()
    look_type = ListedWorkLook if only_listed_work else StateGathering
    gathering = look_type.open_in(
        private_folder=private_folder,
        made_at=made_at or datetime.now(tz=UTC),
        remote_root=remote_root,
        registry=registry or CheckoutRegistry.registry_of_working_directory(),
        landing_repositories=landing_repository,
        pull_requests=GitHubPullRequestSource.from_environment(
            client=client or RememberingGitHubClient.for_many_reads(),
            reads_mergeable_states=True,
            reads_draft_mergeable_states=True,
            reads_changed_line_counts=True,
            reads_review_threads=True,
            reads_upstream_pull_requests=False,
            lists_pull_requests=not only_listed_work,
        ),
        owner=owner,
        skipped_plan_commits=frozenset(
            GitCommit(object_hash=name) for name in skipped_plan_version
        ),
        previous=(
            Observations() if rebuild else Observations.read_from(folder=private_folder)
        ),
        progress=progress,
    )
    seen = gathering.observations()
    observations = replace(
        seen,
        sources=tuple(
            {
                source.distinguishing_name: source
                for source in (*seen.sources, *gathering.look.source_by_name.values())
            }.values()
        ),
    )
    output = private_folder / observations.file_name
    observations.write_to(folder=private_folder)
    for source in gathering.look.source_by_name.values():
        if source.problem is not None:
            logger.warning(f"{source.name} could not be read: {source.problem}")
            progress.name_unread(name=source.name, reason=source.problem)
    ends = Counter(
        f"{work.end.state} ({work.end.certainty})"
        for work in observations.works
        if work.end is not None
    )
    work_count = CountedNoun(count=len(observations.works), singular="item").text
    logger.info(f"{work_count} looked at, in {output.as_posix()}")
    for name, count in ends.most_common():
        logger.info(f"  {count} {name}")
    session_merges = CountedNoun(
        count=sum(
            work.pull_request is not None
            and work.pull_request.merge_credit is MergeCredit.SESSION_COMMITS
            for work in observations.works
        ),
        singular="merged pull request",
    ).text
    logger.info(
        f"{session_merges} counted as yours by the commits of an assistant alone"
    )
