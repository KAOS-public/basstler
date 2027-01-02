"""
The errors publishing and building the plan site raise.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path, PurePath
from typing import TYPE_CHECKING, Any

from krrood.exceptions import DataclassException

from basstler.credential_redaction import CredentialRedaction
from basstler.class_property import classproperty
from basstler.exit_codes import CommandFailure, StackExitCode
from basstler.git.commands import GitCommandFailed, GitCommandResult
from basstler.github.credential import GitHubCommand
from basstler.github.exceptions import (
    GitHubCallFailed,
    GitHubRequestFailed,
    GitHubUnreachableError,
    REDIRECTION_STATUSES,
)
from basstler.github.repository import GitHubAddress, Repository
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan_site.published_site import SiteFileClient
from basstler.playbook.session_start import StepReport

if TYPE_CHECKING:
    from basstler.plan_site.hub import HubFileKey
    from basstler.plan_site.site_read import SiteReadFix

# %% publishing the site


@dataclass(kw_only=True)
class NotesRepositoryUnresolvedError(DataclassException, LookupError):
    """
    Raised when the notes remote names no GitHub repository, so there is nothing to
    publish the site for.
    """

    notes_remote: str
    """
    The notes remote as configured.
    """

    def error_message(self) -> str:
        return CredentialRedaction.from_environment().redacted(
            text=f"the notes remote '{self.notes_remote}' names no GitHub repository"
        )

    def suggest_correction(self) -> str:
        return (
            "point the notes remote at a GitHub repository with /setup-personal-notes"
        )


@dataclass(kw_only=True)
class SiteRepositoryUnreachableError(CommandFailure, DataclassException):
    """
    Raised when GitHub refuses to show the site repository, so whether it exists, and
    whether creating it would help, is not known.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.GITHUB_REQUEST_FAILED

    site_repository: Repository
    """
    The repository that builds and serves the plan site.
    """
    refusal: GitHubCallFailed
    """
    Why GitHub would not show it.
    """
    fix: SiteReadFix
    """
    What makes it readable again, chosen by why it could not be read.
    """

    def error_message(self) -> str:
        return (
            f"cannot read the site repository {self.site_repository.full_name}, "
            f"so whether it exists is not known: {self.refusal.error_message()}"
        )

    def suggest_correction(self) -> str:
        return f"Do not create it again: it may exist. {self.fix.describe()}"


class PushRefusal(StrEnum):
    """
    Why GitHub refused a push, each member's value the text git reports it with.
    """

    NO_CREDENTIAL = "could not read Username"
    """
    Git has no credential to push to GitHub over HTTPS.
    """

    MISSING_WORKFLOW_SCOPE = "without `workflow` scope"
    """
    The credential's OAuth token may not write workflow files.
    """

    @classmethod
    def read_from(cls, *, error_output: str) -> PushRefusal | None:
        """
        :param error_output: What git printed refusing a push.
        :return: The refusal it reports, ``None`` when it reports none of these.
        """
        return next((refusal for refusal in cls if refusal in error_output), None)

    @property
    def fix(self) -> GitHubCommand:
        """
        The command that lifts the refusal.
        """
        match self:
            case PushRefusal.NO_CREDENTIAL:
                return GitHubCommand.LOG_IN
            case PushRefusal.MISSING_WORKFLOW_SCOPE:
                return GitHubCommand.REFRESH_WORKFLOW_SCOPE


@dataclass(kw_only=True)
class PublicationPushRefusedError(GitCommandFailed):
    """
    Raised when a repository refuses a push publishing the plan site.
    """

    notes_remote: str
    """
    The notes remote, whose transport publication reaches every repository over.
    """

    notes_repository: Repository
    """
    The repository :attr:`notes_remote` points at.
    """

    @classmethod
    def from_push(
        cls, *, push: GitCommandResult, notes_remote: str, notes_repository: Repository
    ) -> PublicationPushRefusedError:
        """
        :param push: The refused push.
        :param notes_remote: The notes remote.
        :param notes_repository: The repository the notes remote points at.
        :return: The error reporting it.
        """
        return cls(
            status=push.exit_status,
            detail=push.error_output,
            arguments=push.arguments,
            notes_remote=notes_remote,
            notes_repository=notes_repository,
        )

    @property
    def refusal(self) -> PushRefusal | None:
        """
        Why the push was refused, ``None`` when git does not say.
        """
        return PushRefusal.read_from(error_output=self.detail)

    def suggest_correction(self) -> str:
        """
        :return: Unlike :meth:`ExternalCallFailed.suggest_correction`, the fix for
            :attr:`refusal`, every fix when git names none, and reaching GitHub over SSH.
        """
        refusals = [self.refusal] if self.refusal else list(PushRefusal)
        fixes = " or ".join(f"`{refusal.fix}`" for refusal in refusals)
        ssh_url = self.notes_repository.clone_url_under(root=GitHubAddress.SSH)
        return CredentialRedaction.from_environment().redacted(
            text=f"run {fixes}, or reach GitHub over SSH: point the notes remote "
            f"'{self.notes_remote}' at {ssh_url}, and publication pushes every "
            "repository over SSH"
        )


# %% reading the hub file


@dataclass(kw_only=True)
class RegistryUnreadableError(DataclassException):
    """
    Raised when the registry's notes branch cannot be fetched, so the site cannot know
    which repositories to publish.
    """

    registry: Repository
    """
    The repository whose notes hold the hub file.
    """

    notes_branch: str
    """
    The branch the hub file was looked for on.
    """

    private_repository_correction: str
    """
    How the build comes to read the registry should it be private, as a clause of the
    correction.
    """

    def error_message(self) -> str:
        return f"cannot fetch {self.notes_branch} from the registry {self.registry}"

    def suggest_correction(self) -> str:
        return (
            f"Check that {self.registry} exists, that it has a {self.notes_branch} "
            f"branch, and that you can read it: log in with `{GitHubCommand.LOG_IN}` on "
            "your own computer. The site's build reads it with a credential of its own: "
            f"{self.private_repository_correction}."
        )


@dataclass(kw_only=True)
class NoRegistryNamed(DataclassException, LookupError):
    """
    Raised when a command is given no registry and the checkout it runs in names none.
    """

    working_directory: Path
    """
    The directory the command ran in.
    """

    def error_message(self) -> str:
        return f"the notes of the checkout at {self.working_directory} name no registry"

    def suggest_correction(self) -> str:
        return "name the registry with --registry <owner>/<repository>"


@dataclass(kw_only=True)
class MissingHubFileKeyError(DataclassException, KeyError):
    """
    Raised when a hub file lacks a key it cannot be read without.
    """

    hub_path: PurePath
    """
    The hub file, relative to the notes branch's root.
    """

    key: HubFileKey
    """
    The key it lacks.
    """

    def error_message(self) -> str:
        return f"{self.hub_path.as_posix()} has no '{self.key}'"

    def suggest_correction(self) -> str:
        return f"add '{self.key}' to it on the notes branch"


@dataclass(kw_only=True)
class MalformedHubEntryError(DataclassException, ValueError):
    """
    Raised when a hub file lists something that is no repository.
    """

    hub_path: PurePath
    """
    The hub file, relative to the notes branch's root.
    """

    entry: Any
    """
    What it lists, as its YAML reads.
    """

    def error_message(self) -> str:
        return CredentialRedaction.from_environment().redacted(
            text=f"{self.hub_path.as_posix()} lists {self.entry!r}, which is no repository"
        )

    def suggest_correction(self) -> str:
        return "write it as 'owner/name' on the notes branch, or remove it"


@dataclass(kw_only=True)
class MalformedHubListError(DataclassException, ValueError):
    """
    Raised when a hub file's repositories are written as something else than a list.
    """

    hub_path: PurePath
    """
    The hub file, relative to the notes branch's root.
    """

    listed: Any
    """
    What it holds in place of the list, as its YAML reads.
    """

    def error_message(self) -> str:
        return CredentialRedaction.from_environment().redacted(
            text=f"{self.hub_path.as_posix()} holds {self.listed!r} where it lists its "
            "repositories, which is no list"
        )

    def suggest_correction(self) -> str:
        return (
            "write each repository on a line of its own as '- owner/name' on the notes "
            "branch"
        )


@dataclass(kw_only=True)
class RegistryFileMissing(DataclassException, LookupError):
    """
    Raised when the registry's notes lack a file a command needs.
    """

    registry: Repository
    """
    The repository whose notes were read.
    """

    path: Path
    """
    The missing file, relative to the notes branch's root.
    """

    def error_message(self) -> str:
        return f"the notes of {self.registry} hold no {self.path.as_posix()}"

    def suggest_correction(self) -> str:
        return f"save {self.path.name} to the notes branch of {self.registry}"


@dataclass(kw_only=True)
class RankingUnreadable(DataclassException, LookupError):
    """
    Raised when the ranking of what to work on next cannot be read from the plan site.
    """

    registry: Repository
    """
    The repository whose hub file names the site.
    """

    site_url: str | None
    """
    The site's address, ``None`` when the hub file names none.
    """

    failure: GitHubCallFailed | None = None
    """
    Why reading the site failed, ``None`` when there was no site to read or what it
    answered is no ranking.
    """

    def error_message(self) -> str:
        if self.site_url is None:
            return f"the hub file of {self.registry} names no plan site"
        if not SiteFileClient.can_read(address=self.site_url):
            return (
                f"the site_url in the hub file of {self.registry} is no well-formed web "
                "address starting with http:// or https://, so there is no ranking of "
                "what to work on next"
            )
        return self.shown(
            text=f"{self.site_url} gives no ranking of what to work on next: "
            f"{self.site_answer}"
        )

    @staticmethod
    def shown(*, text: str) -> str:
        """
        :param text: What is said of a site.
        :return: It without a credential and without what steers a terminal.
        """
        return CredentialRedaction.from_environment().redacted(
            text=StepReport.printable(text=text)
        )

    @property
    def site_answer(self) -> str:
        """
        Why what the site answered, or did not, gives no ranking.
        """
        match self.failure:
            case GitHubRequestFailed(status=status) if status in REDIRECTION_STATUSES:
                return "it redirects to what is no such web address"
            case GitHubRequestFailed(status=status):
                return f"it answered with status {status}"
            case GitHubUnreachableError(reason=reason):
                return f"it did not answer: {reason}"
            case _:
                return "what it answered is no ranking this release of basstler reads"

    def suggest_correction(self) -> str:
        if self.site_url is None:
            return (
                "publish the plan site with /setup-personal-notes; a site served on "
                "your own computer shows its ranking with `basstler plan-site open`"
            )
        if not SiteFileClient.can_read(address=self.site_url):
            return (
                f"name the site's whole address as site_url in the "
                f"{SiteProjectLocation.PLAN_HUB.name} of {self.registry}, "
                "percent-encoding spaces and non-ASCII letters in its path"
            )
        return (
            "open the address in a browser: it must show the plan site without a login. "
            "If it does, update basstler in case a newer release built the site, else "
            "build the site again"
        )


@dataclass(kw_only=True)
class RankingFileUnreadable(DataclassException, ValueError):
    """
    Raised when a file named as a ranking of what to work on next holds none.
    """

    path: Path
    """
    The file.
    """

    built_at: datetime | None = None
    """
    When an older release of basstler made the ranking it holds, ``None`` when it holds
    none of such a release.
    """

    def error_message(self) -> str:
        if self.built_at is not None:
            return (
                f"an older release of basstler made the ranking of {self.built_at:%Y-%m-%d} "
                f"in {self.path.as_posix()}, which does not say all this release reads"
            )
        return f"{self.path.as_posix()} holds no ranking this release of basstler reads"

    def suggest_correction(self) -> str:
        return (
            "name the recommendations.json a site build of the current release wrote, "
            "update basstler in case a newer release wrote this one, or leave the option "
            "out to read the published one"
        )


@dataclass(kw_only=True)
class RankingOutdated(RankingUnreadable):
    """
    Raised when an older release of basstler made the site's ranking, which lacks what
    this release reads.
    """

    built_at: datetime
    """
    When the ranking was made.
    """

    build_command: str
    """
    The command that starts the site's build.
    """

    def error_message(self) -> str:
        """
        :meth:`RankingUnreadable.error_message`, naming the older release as the cause.
        """
        return self.shown(
            text=f"an older release of basstler made the ranking of {self.built_at:%Y-%m-%d} "
            f"at {self.site_url}, which does not say all this release reads"
        )

    def suggest_correction(self) -> str:
        """
        :meth:`RankingUnreadable.suggest_correction`, which is always a new build.
        """
        return (
            "build the site again, which uses the current release: run "
            f"`{self.build_command}` in a checkout of {self.registry}"
        )


@dataclass(kw_only=True)
class PlansCheckoutFailedError(DataclassException):
    """
    Raised when a fetched notes branch's plans cannot be written out, so publishing the
    repository would show none of them.
    """

    repository: Repository
    """
    The repository whose notes branch was fetched.
    """

    error_output: str
    """
    What git printed refusing to check the plans out.
    """

    def error_message(self) -> str:
        return f"cannot check out the plans of {self.repository}: {self.error_output}"

    def suggest_correction(self) -> str:
        return "build the site again; if it fails the same way, fetch the notes branch by hand"


# %% storing the token


@dataclass(kw_only=True)
class PlanSiteUnrecordedError(DataclassException, LookupError):
    """
    Raised when the notes branch records no plan site, so a token has no build to start.
    """

    notes_branch: str
    """
    The notes branch that was read.
    """

    def error_message(self) -> str:
        return f"{self.notes_branch} records no plan site"

    def suggest_correction(self) -> str:
        return "set the plan site up with /setup-personal-notes"


@dataclass(kw_only=True)
class PlanSiteTokenNotEnteredError(DataclassException, ValueError):
    """
    Raised when no token was typed at the hidden terminal prompt that asks for it.
    """

    secret: str
    """
    The secret the token was to be stored as.
    """

    terminal: bool
    """
    Whether a terminal was attached to ask on.
    """

    def error_message(self) -> str:
        if not self.terminal:
            return (
                f"{self.secret} is asked for only at a hidden terminal prompt, and no "
                "terminal is attached"
            )
        return f"no token was entered for {self.secret}"

    def suggest_correction(self) -> str:
        return (
            "run the command in your own terminal and paste the token at its hidden "
            "prompt; never paste it into a chat, a command line or a file"
        )


# %% serving the site on this computer


@dataclass(kw_only=True)
class UserServiceInstallError(DataclassException):
    """
    Raised when the plan site's user service cannot be installed.
    """

    reason: str
    """
    What the program controlling the service answered, or that there is none.
    """

    def error_message(self) -> str:
        return f"the plan site's user service was not installed: {self.reason}"

    def suggest_correction(self) -> str:
        return (
            "The service needs systemd, or on Windows the Task Scheduler; without it, "
            "run `basstler plan-site serve` yourself."
        )


@dataclass(kw_only=True)
class LocalSitePortTaken(DataclassException):
    """
    Raised when the port the local plan site is to be served on is already taken.
    """

    port: int
    """
    The port another server listens on.
    """

    def error_message(self) -> str:
        return f"another server already listens on 127.0.0.1:{self.port}"

    def suggest_correction(self) -> str:
        return (
            f"Stop that server, or choose a free port with --port; `ss -ltnp | grep "
            f":{self.port}` names it, and on Windows `netstat -ano | findstr "
            f":{self.port}` its process id."
        )


# %% ranking the work


@dataclass(kw_only=True)
class CardWithoutOffer(DataclassException, LookupError):
    """
    Raised when a plan item is ranked as work to take up and its card offers nothing
    that does.
    """

    card_url: str
    """
    The address of the item's card.
    """

    def error_message(self) -> str:
        return f"{self.card_url} is ranked as work to take up, and its card offers none"

    def suggest_correction(self) -> str:
        return (
            "compare the item's status and pull request with what its card shows: the "
            "ranking and the plan's page read them differently"
        )


# %% a person's answers


@dataclass(kw_only=True)
class AnswerFolderRefused(DataclassException, PermissionError):
    """
    Raised instead of keeping a person's answers where others may read them.
    """

    folder: Path
    """
    The folder they would lie in, wherever links lead.
    """

    checkout: Path
    """
    The checkout or bare repository holding it.
    """

    public_repository: Repository | None
    """
    The public repository it is a checkout of, ``None`` when nobody could say who can
    read its repository.
    """

    def error_message(self) -> str:
        place = f"{self.folder.as_posix()} lies in the git repository {self.checkout.as_posix()}"
        if self.public_repository is not None:
            return f"{place} of {self.public_repository}, which is public"
        return f"{place}, and it cannot be read whether its repository is public"

    def suggest_correction(self) -> str:
        return "name a folder outside it with --answers-folder; your answers are yours alone"
