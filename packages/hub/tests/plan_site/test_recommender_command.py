"""
Tests for basstler.plan_site.recommender_command: printing the registry's priority
policy and checking every hub plan's focus against it.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from basstler.github.repository import Repository
from basstler.plan.exceptions import UnknownManifestValue
from basstler.plan.model import ManifestKey, PlanDocument, PlanManifest
from basstler.plan_site.contribution import HubContribution
from basstler.plan_site.exceptions import (
    MalformedHubEntryError,
    NoRegistryNamed,
    RegistryFileMissing,
    RegistryUnreadableError,
)
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan_site.recommender_command import (
    HubPriorityPolicy,
    RecommenderExitCode,
    check_focus,
    check_plan_focus,
    recommender_app,
    show_policy,
)
from basstler.playbook.command_group import CommandGroup
from basstler.recommender.locations import RecommenderProjectLocation
from basstler.recommender.priority_policy import (
    DefaultPriorityPolicy,
    PriorityPolicy,
)
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation, PriorityPolicyFile
from basstler_testing.manifest_builders import (
    PLAN_UNDER_TEST_ID,
    manifest_item,
    minimal_plan,
)
from basstler_testing.plan_site.notes_remote import publish_notes

REGISTRY = Repository(owner="owner", name="registry")
"""
The repository whose notes hold the policy and the hub file under test.
"""

POLICY_TEXT = TextFile(path=PriorityPolicyFile.EVERY_SECTION.value).read()
"""
A policy file declaring focus areas.
"""

POLICY = PriorityPolicy.from_yaml(text=POLICY_TEXT)
"""
The policy :data:`POLICY_TEXT` holds.
"""

HUB = PlanHub(registry=str(REGISTRY), repositories=[str(REGISTRY)])
"""
A hub file listing the registry itself as its one repository.
"""


def publish_registry_without_policy(
    remote_root: Path, plan_overrides: dict | None = None
) -> None:
    """
    Publish the registry's notes with :data:`HUB` and one plan, whose owner has written
    no policy.

    :param remote_root: The directory standing in for GitHub.
    :param plan_overrides: Keys replacing :func:`minimal_plan`'s.
    """
    publish_notes(
        remote_root,
        REGISTRY,
        {
            Path(SiteProjectLocation.PLAN_HUB.name): HUB.to_text(),
            Path(PLAN_UNDER_TEST_ID) / PlanDocument.MANIFEST: yaml.safe_dump(
                minimal_plan(**(plan_overrides or {}))
            ),
        },
    )


def publish_registry(remote_root: Path, plan_overrides: dict | None = None) -> None:
    """
    Publish the registry's notes: the policy, and, given a plan, :data:`HUB` and that
    one plan.

    :param remote_root: The directory standing in for GitHub.
    :param plan_overrides: Keys replacing :func:`minimal_plan`'s, ``None`` for notes
        with neither a hub file nor a plan.
    """
    files = {Path(RecommenderProjectLocation.PRIORITY_POLICY.name): POLICY_TEXT}
    if plan_overrides is not None:
        files[Path(SiteProjectLocation.PLAN_HUB.name)] = HUB.to_text()
        files[Path(PLAN_UNDER_TEST_ID) / PlanDocument.MANIFEST] = yaml.safe_dump(
            minimal_plan(**plan_overrides)
        )
    publish_notes(remote_root, REGISTRY, files)


# %% showing the policy


def test_the_policy_is_printed_as_it_renders(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """
    The output is the policy as :meth:`PriorityPolicy.render` writes it.
    """
    publish_registry(tmp_path, {})

    status = show_policy(REGISTRY, str(tmp_path))

    assert (status, capsys.readouterr().out.strip()) == (
        RecommenderExitCode.SUCCESS,
        POLICY.render().strip(),
    )


def test_a_registry_without_a_policy_shows_the_default_and_how_to_replace_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """
    The policy alone is on the standard output, so it can be saved as the owner's file.
    """
    publish_registry_without_policy(tmp_path)

    status = show_policy(REGISTRY, str(tmp_path))

    printed = capsys.readouterr()
    default_policy = DefaultPriorityPolicy.read_shipped()
    assert (status, printed.out.strip(), printed.err.strip()) == (
        RecommenderExitCode.SUCCESS,
        default_policy.render().strip(),
        default_policy.default_policy_notice,
    )


def test_the_default_policy_is_shown_where_no_registry_is_named(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    Outside any checkout there are no notes to name a registry.
    """
    monkeypatch.chdir(tmp_path)

    status = show_policy()

    assert (status, capsys.readouterr().out.strip()) == (
        RecommenderExitCode.SUCCESS,
        DefaultPriorityPolicy.read_shipped().render().strip(),
    )


def test_the_focus_check_is_refused_where_no_registry_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    With no registry no plan is checked, which is not a pass.
    """
    monkeypatch.chdir(tmp_path)

    with pytest.raises(NoRegistryNamed) as refused:
        check_focus()

    assert refused.value.working_directory == tmp_path


def test_a_registry_whose_notes_cannot_be_fetched_is_refused(tmp_path: Path):
    """
    A registry with no notes branch fails as the hub file's read does.
    """
    with pytest.raises(RegistryUnreadableError) as refused:
        HubPriorityPolicy.from_registry(registry=REGISTRY, remote_root=str(tmp_path))

    assert refused.value.registry == REGISTRY


def test_a_registry_without_a_hub_file_shows_its_policy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """
    The policy can be written and checked before the hub file is.
    """
    publish_registry(tmp_path)

    status = show_policy(REGISTRY, str(tmp_path))

    assert (status, capsys.readouterr().out.strip()) == (
        RecommenderExitCode.SUCCESS,
        POLICY.render().strip(),
    )


# %% checking the plans' focus


def test_plans_serving_declared_areas_pass_the_focus_check(tmp_path: Path):
    """
    The hub's one plan serves an area the policy declares.
    """
    publish_registry(tmp_path, {"focus": [POLICY.focus_areas[0].name]})

    assert check_focus(REGISTRY, str(tmp_path)) == RecommenderExitCode.SUCCESS


def test_a_plan_and_an_item_serving_undeclared_areas_are_named_by_plan(
    tmp_path: Path,
):
    """
    Each undeclared ``focus`` is listed under its plan's path on the site.
    """
    items = [manifest_item("a", focus="side-work")]
    publish_registry(tmp_path, {"focus": ["hobby"], "items": items})
    hub_policy = HubPriorityPolicy(hub=HUB, policy=POLICY)

    assert hub_policy.undeclared_focus_for_hub_plans(remote_root=str(tmp_path)) == {
        f"{REGISTRY}/{PLAN_UNDER_TEST_ID}": (
            UnknownManifestValue(
                key=ManifestKey.FOCUS, value="hobby", item_identifier=None
            ),
            UnknownManifestValue(
                key=ManifestKey.FOCUS, value="side-work", item_identifier="a"
            ),
        )
    }


def test_an_undeclared_focus_fails_the_focus_check(tmp_path: Path):
    """
    The command's status says a plan serves an area the policy does not declare.
    """
    publish_registry(tmp_path, {"focus": ["hobby"]})

    assert check_focus(REGISTRY, str(tmp_path)) == RecommenderExitCode.UNDECLARED_FOCUS


def test_a_plan_that_is_not_valid_is_left_out_of_the_focus_check(tmp_path: Path):
    """
    A plan whose ``focus`` has the wrong shape is plan validation's to report.
    """
    publish_registry(tmp_path, {"focus": "hobby"})
    hub_policy = HubPriorityPolicy(hub=HUB, policy=POLICY)

    assert hub_policy.undeclared_focus_for_hub_plans(remote_root=str(tmp_path)) == {}


def test_an_entry_that_names_no_repository_ends_the_focus_check(tmp_path: Path):
    """
    A repository left out would pass a check none of its plans went through.
    """
    publish_registry(tmp_path, {})
    hub_policy = HubPriorityPolicy(
        hub=PlanHub(registry=str(REGISTRY), repositories=[str(REGISTRY), "oops"]),
        policy=POLICY,
    )

    with pytest.raises(MalformedHubEntryError):
        hub_policy.undeclared_focus_for_hub_plans(remote_root=str(tmp_path))


def test_a_registry_without_a_hub_file_is_refused_by_the_focus_check(tmp_path: Path):
    """
    With no hub file no plan is checked, which is not a pass.
    """
    publish_registry(tmp_path)

    with pytest.raises(RegistryFileMissing) as refused:
        check_focus(REGISTRY, str(tmp_path))

    assert refused.value == RegistryFileMissing(
        registry=REGISTRY, path=SiteProjectLocation.PLAN_HUB
    )


def test_no_focus_fails_the_focus_check_of_a_registry_without_a_policy(tmp_path: Path):
    """
    The default policy declares no areas, which is no reason to correct a plan.
    """
    publish_registry_without_policy(tmp_path, {"focus": ["hobby"]})

    assert check_focus(REGISTRY, str(tmp_path)) == RecommenderExitCode.SUCCESS


# %% checking one plan's focus


def test_one_plan_serving_no_undeclared_area_passes_its_focus_check():
    """
    The dataset's plan names no focus at all.
    """
    status = check_plan_focus(
        DatasetLocation.PLAN.value, PriorityPolicyFile.EVERY_SECTION.value
    )

    assert status == RecommenderExitCode.SUCCESS


def test_one_plans_undeclared_focus_fails_its_check_and_is_named(
    capsys: pytest.CaptureFixture[str],
):
    """
    The plan serves an area the policy does not declare, which is named under its id.
    """
    plan = PlanManifest.from_file(path=DatasetLocation.PLAN_WITH_UNDECLARED_FOCUS.value)
    undeclared = UnknownManifestValue(
        key=ManifestKey.FOCUS,
        value=plan.content[ManifestKey.FOCUS.key][0],
        item_identifier=None,
    )

    status = check_plan_focus(
        DatasetLocation.PLAN_WITH_UNDECLARED_FOCUS.value,
        PriorityPolicyFile.EVERY_SECTION.value,
    )

    assert status == RecommenderExitCode.UNDECLARED_FOCUS
    assert (
        f"{plan.identifier}: {undeclared.error_message()}"
        in capsys.readouterr().err.splitlines()
    )


# %% joining the default playbook


def test_the_hub_adds_the_recommender_commands_to_the_default_playbook():
    """
    Installing basstler mounts ``basstler recommender`` with no playbook opt-in.
    """
    assert CommandGroup(app=recommender_app) in HubContribution.playbook_components
