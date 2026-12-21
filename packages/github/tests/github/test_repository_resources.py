"""
Tests for github/repository_resources.py: reads bound to the model they parse, and
writes bound to the resource they change.
"""

from __future__ import annotations

from http import HTTPStatus


from basstler.github.actions_settings import (
    ActionsEnabling,
    ActionsPermissions,
    ActionsPermissionsRead,
    WorkflowDetails,
    WorkflowEnabling,
)
from basstler.github.repository import Repository
from basstler.github.user_steps import AllowActions, EnableWorkflow
from basstler.locations import WorkflowLocation

from basstler_testing.github.path_answering_client import PathAnsweringClient

# %% reading

REPOSITORY = Repository(owner="an-owner", name="a-project")
"""
The repository every read and write here is for.
"""


def test_a_read_parses_the_served_resource_into_its_bound_model():
    """
    A read parses the served resource into its bound model.
    """
    client = PathAnsweringClient(
        answers={REPOSITORY.actions_permissions_path: {"enabled": True}}
    )
    reading = ActionsPermissionsRead(repository=REPOSITORY).attempt(client=client)
    assert reading.resource == ActionsPermissions(enabled=True)


def test_a_refused_read_parses_nothing_and_keeps_github_s_refusal():
    """
    A refused read parses nothing and keeps github s refusal.
    """
    client = PathAnsweringClient(forbidden={REPOSITORY.actions_permissions_path})
    reading = ActionsPermissionsRead(repository=REPOSITORY).attempt(client=client)
    assert (reading.resource, reading.response.failure.status) == (
        None,
        HTTPStatus.FORBIDDEN,
    )


# %% writing a resource


def test_each_setting_write_names_the_setting_it_changes():
    """
    Each setting write names the setting it changes.
    """
    assert (ActionsEnabling.resource_type, WorkflowEnabling.resource_type) == (
        ActionsPermissions,
        WorkflowDetails,
    )


def test_each_setting_write_is_taken_by_hand_as_its_own_user_step():
    """
    Each setting write is taken by hand as its own user step.
    """
    assert (
        ActionsEnabling(repository=REPOSITORY).manual_step,
        WorkflowEnabling(
            repository=REPOSITORY, workflow_path=WorkflowLocation.MARK_VIEWED
        ).manual_step,
    ) == (
        AllowActions(repository=REPOSITORY, known_off=True),
        EnableWorkflow(
            repository=REPOSITORY, workflow_path=WorkflowLocation.MARK_VIEWED
        ),
    )
