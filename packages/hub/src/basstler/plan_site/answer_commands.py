"""
The ``basstler recommender`` commands a person answers about their work with: putting it
off and undoing that.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from cyclopts import Group, Parameter, validators
from cyclopts.types import ExistingFile

from basstler.github.repository import GitHubAddress
from basstler.github.repository_option import RepositoryOption
from basstler.plan_site.answer_folder import AnswerFolderCheck
from basstler.plan_site.recommender_command import (
    RankingSource,
    RecommenderExitCode,
    recommender_app,
)
from basstler.recommender.answer_store import AnswerStore
from basstler.recommender.exceptions import EndNotAhead, NotPutOff
from basstler.recommender.work_answer import (
    PutOff,
    PutOffUntilDay,
    PutOffUntilOver,
)
from basstler.recommender.work_name import KnownNames, WorkName, WorkReference
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

put_off_end = Group(
    "Until when", validator=validators.LimitedChoice(1, 1), default_parameter=None
)
"""
The options saying until when work is put off, exactly one of which is given.
"""

# %% what the commands are given


@Parameter(name="*")
@dataclass(frozen=True, kw_only=True)
class PutOffEnd:
    """
    Until when work is put off: a day, or the end of other work.
    """

    until: Annotated[date | None, Parameter(group=put_off_end)] = None
    """
    The day the work is back, as ``2030-03-06``, in this computer's time zone.
    """

    until_over: Annotated[str | None, Parameter(group=put_off_end)] = None
    """
    The name of other work, which has to be over first.
    """

    def put_off(self, *, work: WorkReference, known: KnownNames) -> PutOff:
        """
        :param work: The work to put off.
        :param known: The names of the work there is.
        :return: The answer putting it off from now on.
        :raises EndNotAhead: If the day is not ahead, or the work would await itself.
        :raises UnknownWork: If there is no unfinished work to await by that name.
        """
        now = datetime.now(UTC).astimezone()
        if self.until_over is not None:
            awaited_work = known.find(name=self.until_over)
            if awaited_work == work:
                raise EndNotAhead(end=f"{self.until_over} is over")
            return PutOffUntilOver(
                answer_id=uuid4(), work=work, answered_at=now, awaited_work=awaited_work
            )
        # the last day of the calendar has no day after it to compute a zone with
        if not now.date() < self.until < date.max:
            raise EndNotAhead(end=f"{self.until}")
        back_at = datetime.combine(self.until, time()).astimezone()
        return PutOffUntilDay(
            answer_id=uuid4(), work=work, answered_at=now, back_at=back_at
        )


@Parameter(name="*")
@dataclass(frozen=True, kw_only=True)
class AnswerFolderOption:
    """
    Where a person's answers are kept.
    """

    answers_folder: Path | None = None
    """
    The folder of the log of answers, by default one in the user's configuration
    directory.

    It is made when missing.
    """

    def writable_store(self) -> AnswerStore:
        """
        :return: The store of the folder.
        :raises AnswerFolderRefused: If others may read what the folder holds.
        """
        store = AnswerStore.kept_in(folder=self.answers_folder)
        AnswerFolderCheck(log_path=store.log_path).refuse_folder_others_may_read()
        return store


@Parameter(name="*")
@dataclass(frozen=True, kw_only=True)
class PutOffOptions(AnswerFolderOption):
    """
    Where a person's answers are kept, and which ranking says what work there is.
    """

    registry: RepositoryOption = None
    """
    The repository whose hub file names the site, by default the registry the checkout's
    notes name.
    """

    remote_root: str = GitHubAddress.WEB.value
    """
    Where repositories are fetched from: GitHub, or a directory standing in for it.
    """

    ranking: ExistingFile | None = None
    """
    A ``recommendations.json`` a site build wrote, read in place of the published one.
    """

    def known_names(self) -> KnownNames:
        """
        :return: The name of every task of the ranking and of all other unfinished work
            it holds.
        """
        ranking = RankingSource(
            file=self.ranking, registry=self.registry, remote_root=self.remote_root
        ).read()
        unfinished = ranking.refill.unfinished_work if ranking.refill else ()
        ranked = (task.work for task in ranking.tasks)
        return KnownNames(names=tuple(dict.fromkeys((*ranked, *unfinished))))


# %% the commands


@recommender_app.command(name="put-off")
def put_off(
    work: str, end: PutOffEnd | None = None, options: PutOffOptions | None = None
) -> RecommenderExitCode:
    """
    Leave a task out of the day until a day, or until other work is over.

    :param work: The name of the work, as ``next --json`` gives it:
        ``owner/repo:plan/item`` or ``owner/repo#12``.
    :param end: Until when.
    :param options: Where the answer is kept, and which ranking says what work there is.
    :raises UnknownWork: If the ranking knows no such unfinished work.
    :raises EndNotAhead: If the work could never be put off until then.
    :raises AnswerFolderRefused: If others may read what the folder holds.
    :raises AnswerLogUnreadable: If the folder's file holds no log this release reads.
    """
    chosen = options or PutOffOptions()
    store = chosen.writable_store()
    known = chosen.known_names()
    answer = (end or PutOffEnd()).put_off(work=known.find(name=work), known=known)
    store.add(answers=(answer,))
    logger.info(f"Put off until {answer.end}: {WorkName().write(owned=answer.work)}")
    return RecommenderExitCode.SUCCESS


@recommender_app.command(name="undo")
def undo_put_off(
    work: str, options: AnswerFolderOption | None = None
) -> RecommenderExitCode:
    """
    Put a task that was put off back on the list.

    :param work: The name of the work, as ``next --json`` gives it.
    :param options: Where the answers are kept.
    :raises NotPutOff: If the work is not put off.
    :raises AnswerFolderRefused: If others may read what the folder holds.
    :raises AnswerLogUnreadable: If the folder's file holds no log this release reads.
    """
    store = (options or AnswerFolderOption()).writable_store()
    log = store.read()
    names = tuple(WorkName().write(owned=found) for found in log.standing_put_offs)
    found = KnownNames(names=names).find(name=work, refusal=NotPutOff)
    store.add(answers=log.taking_back_put_offs_of(work=found))
    logger.info(f"Back on the list: {WorkName().write(owned=found)}")
    return RecommenderExitCode.SUCCESS
