"""
Session start catching the fork's default branch up with the upstream, and saying so.

Runs the real session-start script, which needs the full package in the suite's
environment, so it lives with the tests of the distribution that installs every part.
"""

from __future__ import annotations

from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.reference import ReferenceNamespace
from basstler.locations import PluginLocation
from basstler.maintenance.default_branch_sync import BaseOutcome, DefaultBranchReport

from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.hooks.session_start_summary import SummaryLine, summary_value
from basstler_testing.maintenance.forked_scratch_repository import (
    DEFAULT_BRANCH,
    ForkedScratchRepository,
)

# %% the session-start line


def test_session_start_reports_the_catching_up_and_still_starts(
    forked: ForkedScratchRepository,
):
    """
    Session start reports the catching up and still starts.
    """
    repository = forked.repository
    repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
    )
    repository.install_package()
    repository.install_package_environment()
    upstream_tip = forked.advance_upstream(commit_count=2)

    result = repository.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name
    )

    assert result.returncode == 0, result.stderr
    assert forked.local_default_branch_tip() == upstream_tip
    line = summary_value(result.stdout, SummaryLine.DEFAULT_BRANCH)
    assert (
        line
        == DefaultBranchReport(
            outcome=BaseOutcome.FAST_FORWARDED,
            base_branch=DEFAULT_BRANCH,
            upstream=forked.upstream.repository.full_name,
            commits_behind=2,
        ).outcome_line
    )
    assert summary_value(result.stdout, SummaryLine.PLAN_STATE_SHA).startswith(
        str(
            forked.commit_at(
                revision=UnresolvedRevision(
                    expression=f"{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}"
                )
            )
        )
    )
