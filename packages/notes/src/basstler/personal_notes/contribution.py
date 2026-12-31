"""
What basstler-notes adds to the default playbook.
"""

from __future__ import annotations

from dataclasses import dataclass

import basstler.review_comments
import basstler.setup.feature_tips

from basstler.class_property import classproperty
from basstler.locations import PluginLocation
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution
from basstler.playbook.plugin import (
    PackageModuleCommand,
    PluginScriptCommand,
    PostToolUseHook,
    SessionStartHook,
)
from basstler.playbook.skill import Skill
from basstler.session_tool import (
    BuiltInTool,
    CloudSessionTool,
    GitHubTool,
    SessionTool,
)
from basstler.personal_notes.session_start_steps import CitedNamesCheck
from basstler.setup.checks import (
    FeatureTipsCheck,
    IgnoredLocalInstructionsCheck,
    PackageDependenciesCheck,
    SessionStartHookCheck,
    ToolingFilesCheck,
    WrittenLocalInstructionsCheck,
)
from basstler.setup.inspection import setup_app
from basstler.setup.notes_checks import (
    NotesBranchCheck,
    NotesFileCheck,
    StackUpstreamCheck,
    UpstreamReviewsActionCheck,
)
from basstler.setup.notes_location_checks import (
    NotesBranchNameCheck,
    NotesPathCheck,
    NotesRemoteCheck,
    NotesRemoteUrlCheck,
)
from basstler.setup.package_steps import (
    AbandonedEnvironmentRemoval,
    InstalledDependencies,
    ReleaseComparison,
)
from basstler.setup.release_checks import BasstlerVersionCheck, PluginUpdatesCheck
from basstler.setup.session_checks import GitIdentityCheck, NotesRepositoryAccessCheck
from basstler.setup.session_start_steps import PluginUpdatesReport, SetupVerdict
from basstler.setup.steps import ForkSetupSteps

# %% skills


@dataclass(frozen=True, kw_only=True)
class SetupPersonalNotesSkill(Skill):
    """
    The ``/setup-personal-notes`` skill.
    """

    @classproperty
    def title(cls) -> str:
        """
        :attr:`Skill.title`, worded as the imperative it is.
        """
        return "Set up personal notes"

    @classproperty
    def description(cls) -> str:
        return (
            "One-time setup of the personal-notes branch, its configuration and "
            'the package\'s dependencies. Invoke as "/setup-personal-notes". Use '
            "on first setup, or when personal notes, PR progress or plans are not"
            " working."
        )

    @classproperty
    def added_tools(cls) -> tuple[SessionTool, ...]:
        return (
            BuiltInTool.RUN_SHELL_COMMAND,
            BuiltInTool.READ_FILE,
            BuiltInTool.WRITE_FILE,
            BuiltInTool.ASK_USER,
            GitHubTool.READ_GITHUB_USER,
            GitHubTool.READ_LABEL,
            GitHubTool.LIST_ACTIONS,
            GitHubTool.READ_JOB_LOGS,
        )


# %% contribution


@dataclass(frozen=True, kw_only=True)
class NotesContribution(PackageContribution):
    """
    The hooks that set up a session's repositories, load the personal notes and collect
    the review comments, the steps looking after the package and the plugin, the setup
    checks with their verdict and the ``basstler setup`` command, the notes' setup skill
    and the setup steps left to the user.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (
            SetupPersonalNotesSkill(),
            SessionStartHook(
                command=PluginScriptCommand(script=PluginLocation.SESSION_START_SCRIPT)
            ),
            SessionStartHook(
                command=PackageModuleCommand(module=basstler.setup.feature_tips)
            ),
            SessionStartHook(
                command=PackageModuleCommand(module=basstler.review_comments)
            ),
            PostToolUseHook(
                command=PluginScriptCommand(
                    script=PluginLocation.REPOSITORY_ATTACHED_SCRIPT
                ),
                matcher=CloudSessionTool.REGISTER_REPOSITORY_ROOT,
            ),
            CitedNamesCheck(),
            AbandonedEnvironmentRemoval(),
            InstalledDependencies(),
            ReleaseComparison(),
            PluginUpdatesReport(),
            SetupVerdict(),
            NotesRemoteCheck(),
            NotesRemoteUrlCheck(),
            NotesBranchNameCheck(),
            NotesPathCheck(),
            NotesBranchCheck(),
            NotesFileCheck(),
            StackUpstreamCheck(),
            UpstreamReviewsActionCheck(),
            NotesRepositoryAccessCheck(),
            GitIdentityCheck(),
            BasstlerVersionCheck(),
            PluginUpdatesCheck(),
            ToolingFilesCheck(),
            SessionStartHookCheck(),
            IgnoredLocalInstructionsCheck(),
            WrittenLocalInstructionsCheck(),
            PackageDependenciesCheck(),
            FeatureTipsCheck(),
            CommandGroup(app=setup_app),
            ForkSetupSteps(),
        )
