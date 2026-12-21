"""
What a workflow running shards of the suites passes them to balance their shares by the
seconds each test took, and to record those seconds for the next balance.
"""

from __future__ import annotations

from pathlib import Path

from basstler_testing.constants.paths import RepositoryLocation
from basstler_testing.suite_shard import SuiteShardOption
from basstler_testing.workflow_definition import WorkflowJob, WorkflowStep

DURATIONS_RECORD = "${{ runner.temp }}/test-durations.json"
"""
Where a shard records the seconds each test it ran took.
"""

UPLOAD_ARTIFACT = "actions/upload-artifact"
"""
The action keeping a file of a job for after its run.
"""

ALWAYS = "always()"
"""
The condition running a step whether the steps before it passed or failed.
"""


def balancing_fragments(durations: RepositoryLocation) -> list[str]:
    """
    :param durations: The record of the runner's operating system.
    :return: The words a shard's command holds to balance by *durations* and record
        what it ran.
    """
    committed = Path(durations.value).relative_to(RepositoryLocation.ROOT.value)
    return [
        f'{SuiteShardOption.DURATIONS} "${{{{ github.workspace }}}}/{committed.as_posix()}"',
        f'{SuiteShardOption.RECORD_DURATIONS} "{DURATIONS_RECORD}"',
    ]


def durations_upload(job: WorkflowJob) -> WorkflowStep:
    """
    :return: The step of *job* keeping the record of what its shard ran.
    """
    return job.step_using(UPLOAD_ARTIFACT)
