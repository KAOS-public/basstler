"""
Tests for :mod:`basstler.plan_site.plan_page`: which action button each item gets, and
how the page renders it.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from basstler.github.pull_request_state import (
    LivePullRequests,
    PullRequestRecord,
)
from basstler.github.states import RestPullRequestState
from basstler.locations import ProjectLocation
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.model import HandoverRecord, ItemStatus
from basstler.plan.model_scale import (
    ModelChoiceScale,
    ModelScale,
    ModelScaleSetting,
    OwnScale,
)
from basstler.plan.structure import Plan, Track, Wave
from basstler.plan_site.plan_page import PlanPage
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.fixture_plans import (
    PLAN_UNDER_TEST_ID,
    PLAN_UNDER_TEST_REPOSITORY,
)

from .plan_page_builders import (
    SampleSiteAssets,
    item,
    make_renderer,
)

# %% the action each item gets


def test_action_is_start_now_for_a_not_started_item():
    """
    A not-started item with nothing to wait on gets the kickoff command.
    """
    renderer = make_renderer([item("a", ItemStatus.NOT_STARTED)])
    page = renderer.render()
    action = page.cards_by_identifier["a"].action
    assert action.label == "Start now"
    assert action.invocation.command_line == "/plan-item-kickoff test-plan a"


def test_action_none_for_a_not_started_item_while_a_dependency_is_not_ready():
    """
    A not-started item gets no button while a dependency is not ready.
    """
    items = [
        item("a", ItemStatus.NOT_STARTED),
        item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
    ]
    renderer = make_renderer(items)
    page = renderer.render()
    assert page.cards_by_identifier["b"].action is None


def test_action_set_once_every_dependency_is_ready():
    """
    A not-started item gets the kickoff command once every dependency is done.
    """
    items = [
        item("a", ItemStatus.DONE),
        item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
    ]
    renderer = make_renderer(items)
    page = renderer.render()
    assert (
        page.cards_by_identifier["b"].action.invocation.command_line
        == "/plan-item-kickoff test-plan b"
    )


def test_action_set_when_dependency_is_open_and_ready_for_review():
    """
    A dependency whose pull request is ready for review lets its dependent start.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=False)
        }
    }
    items = [
        item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
        item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
    ]
    renderer = make_renderer(
        items, pull_requests_by_repository=pull_requests_by_repository
    )
    page = renderer.render()
    assert page.cards_by_identifier["b"].action is not None


def test_action_none_for_a_not_started_item_when_dependency_is_still_a_draft():
    """
    A dependency whose pull request is a draft holds its dependent's button back.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
        }
    }
    items = [
        item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
        item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
    ]
    renderer = make_renderer(
        items, pull_requests_by_repository=pull_requests_by_repository
    )
    page = renderer.render()
    assert page.cards_by_identifier["b"].action is None


def test_action_ready_check_is_order_independent():
    """
    A dependency listed after its dependent still counts as ready.
    """
    # "b" depends on "a", but "a" appears later in plan.items - the
    # dependency's live_state must still be classified before "b"'s
    # action is computed.
    items = [
        item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
        item("a", ItemStatus.DONE),
    ]
    renderer = make_renderer(items)
    page = renderer.render()
    assert (
        page.cards_by_identifier["b"].action.invocation.command_line
        == "/plan-item-kickoff test-plan b"
    )


def test_action_none_for_a_done_item():
    """
    A done item gets no button.
    """
    renderer = make_renderer([item("a", ItemStatus.DONE)])
    page = renderer.render()
    assert page.cards_by_identifier["a"].action is None


def test_action_is_resolve_for_a_blocked_item():
    """
    A blocked item gets the resolve command, labelled Resolve.
    """
    renderer = make_renderer([item("a", ItemStatus.BLOCKED)])
    page = renderer.render()
    action = page.cards_by_identifier["a"].action
    assert action.label == "Resolve"
    assert action.invocation.command_line == "/plan-item-resolve test-plan a"


@pytest.mark.parametrize("dependency_status", [ItemStatus.DONE, ItemStatus.IN_PROGRESS])
def test_action_is_resolve_for_a_not_started_item_with_a_recorded_blocker(
    dependency_status: ItemStatus,
):
    """
    Its blocker is what to work on, whether or not its dependency is ready.
    """
    waiting = replace(
        item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
        blockers=["A release of a library that carries the fix."],
    )
    page = make_renderer([item("a", dependency_status), waiting]).render()
    card = page.cards_by_identifier["b"]
    assert card.action.invocation.command_line == "/plan-item-resolve test-plan b"
    assert card.pending_start_action is None


@pytest.mark.parametrize("dependency_status", [ItemStatus.DONE, ItemStatus.IN_PROGRESS])
def test_action_is_resolve_for_a_not_started_item_with_an_open_pull_request(
    dependency_status: ItemStatus,
):
    """
    Its work is under way whatever its manifest says, so nothing offers to start it.
    """
    page = make_renderer(
        [
            item("a", dependency_status),
            item("b", ItemStatus.NOT_STARTED, pull_request_number=1, depends_on=["a"]),
        ],
        pull_requests_by_repository={
            PLAN_UNDER_TEST_REPOSITORY: {
                "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
            }
        },
    ).render()
    card = page.cards_by_identifier["b"]
    assert card.action.invocation.command_line == "/plan-item-resolve test-plan b"
    assert card.pending_start_action is None


def test_action_is_resume_for_an_in_progress_item():
    """
    An in-progress item gets the resolve command, labelled Resume.
    """
    renderer = make_renderer([item("a", ItemStatus.IN_PROGRESS)])
    page = renderer.render()
    action = page.cards_by_identifier["a"].action
    assert action.label == "Resume"
    assert action.invocation.command_line == "/plan-item-resolve test-plan a"


def test_action_is_reconsider_for_a_deferred_item():
    """
    A deferred item gets the resolve command, labelled Reconsider.
    """
    renderer = make_renderer([item("a", ItemStatus.DEFERRED)])
    page = renderer.render()
    action = page.cards_by_identifier["a"].action
    assert action.label == "Reconsider"
    assert action.invocation.command_line == "/plan-item-resolve test-plan a"


# %% a plan handed over to someone else


@pytest.mark.parametrize(
    "status",
    [
        ItemStatus.NOT_STARTED,
        ItemStatus.IN_PROGRESS,
        ItemStatus.BLOCKED,
        ItemStatus.DEFERRED,
    ],
)
def test_no_action_for_an_item_of_a_handed_over_plan(status: ItemStatus):
    """
    The receiver works the plan's items, so its sender's page offers none of them.
    """
    renderer = make_renderer([item("a", status)])
    renderer.plan.handover_record = HandoverRecord(receiver_login="receiver")
    card = renderer.render().cards_by_identifier["a"]
    assert (card.action, card.pending_start_action) == (None, None)


def test_no_pending_start_for_an_item_of_a_handed_over_plan():
    """
    Nor does the page offer to start an item once its draft dependency moves on.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
        }
    }
    renderer = make_renderer(
        [
            item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
            item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
        ],
        pull_requests_by_repository=pull_requests_by_repository,
    )
    renderer.plan.handover_record = HandoverRecord(receiver_login="receiver")
    assert renderer.render().cards_by_identifier["b"].pending_start_action is None


@pytest.mark.parametrize("handed_over", [False, True])
def test_a_card_says_why_its_item_is_set_aside(handed_over: bool):
    """
    A deferred item, and every item of a plan handed over, is set aside; the rest are
    not.
    """
    renderer = make_renderer(
        [item("a", ItemStatus.DEFERRED), item("b", ItemStatus.NOT_STARTED)]
    )
    if handed_over:
        renderer.plan.handover_record = HandoverRecord(receiver_login="receiver")
    cards = renderer.render().cards_by_identifier
    assert [cards[identifier].set_aside for identifier in "ab"] == [
        renderer.plan.set_aside_of(item=renderer.plan.items_by_identifier[identifier])
        for identifier in "ab"
    ]


# %% rendered action buttons


def test_render_shows_start_now_button_for_a_not_started_item():
    """
    Render shows start now button for a not started item.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=[item("a", ItemStatus.NOT_STARTED)],
    )
    renderer = PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(),
    )
    output = renderer.render().html
    assert 'data-action-command="/plan-item-kickoff test-plan a"' in output
    assert "Start now" in output


def test_render_shows_resolve_resume_reconsider_buttons_for_underway_items():
    """
    Render shows resolve resume reconsider buttons for underway items.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=[
            item("a", ItemStatus.IN_PROGRESS),
            item("b", ItemStatus.BLOCKED),
            item("c", ItemStatus.DEFERRED),
        ],
    )
    renderer = PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(),
    )
    output = renderer.render().html
    assert 'data-action-command="/plan-item-resolve test-plan a"' in output
    assert 'data-action-command="/plan-item-resolve test-plan b"' in output
    assert 'data-action-command="/plan-item-resolve test-plan c"' in output
    assert "Resume" in output
    assert "Resolve" in output
    assert "Reconsider" in output


def test_render_omits_action_button_for_a_done_item():
    """
    Render omits action button for a done item.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=[item("a", ItemStatus.DONE)],
    )
    renderer = PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(),
    )
    output = renderer.render().html
    assert 'data-action-command="' not in output


SCALE_UNTIL_ONE_IS_PICKED = ModelScaleSetting().scale
"""
The scale a page is rendered on for an owner who picked none.
"""


@pytest.fixture
def own_scale() -> OwnScale:
    """
    :return: The scale of the dataset's builder ``a-table-builder``.
    """
    return ModelScaleSetting.from_file(
        path=DatasetLocation.SITE_PLANS.value
        / ProjectLocation.PERSONAL_MODEL_SCALES.name
        / ModelScaleSetting.personal_file_name(login="a-table-builder")
    ).scale


def render_item_page(
    *items, model_scale: ModelChoiceScale = SCALE_UNTIL_ONE_IS_PICKED
) -> str:
    """
    :param items: The plan's items.
    :param model_scale: The scale the plan's owner picked.
    :return: The plan's page.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=list(items),
    )
    return (
        PlanPage(
            site_assets=SampleSiteAssets.SAMPLE_SITE.value,
            plan=plan,
            roadmap_text="",
            live_pull_requests=LivePullRequests(),
            model_scale=model_scale,
        )
        .render()
        .html
    )


@pytest.mark.parametrize("difficulty", list(ItemDifficulty))
def test_render_lists_every_scales_choice_for_the_items_difficulty(difficulty):
    """
    The picker offers one option per scale, each with that scale's model and effort.
    """
    output = render_item_page(item("a", ItemStatus.NOT_STARTED, difficulty=difficulty))
    for scale in ModelScale:
        choice = scale.choices[difficulty]
        assert (
            f'<li role="option" data-model="{choice.model}" '
            f'data-effort="{choice.effort}"'
        ) in output
        assert (
            f'{scale.label}: <span class="model-picker-choice">{choice.label}</span>'
        ) in output


@pytest.mark.parametrize("status", [ItemStatus.NOT_STARTED, ItemStatus.IN_PROGRESS])
@pytest.mark.parametrize("scale", list(ModelScale))
def test_render_preselects_the_choice_of_the_owners_scale_on_the_action_button(
    status, scale
):
    """
    Only the owner's scale is selected, and its choice is what the picker holds.
    """
    choice = scale.choices[ItemDifficulty.INTRICATE]
    output = render_item_page(
        item("a", status, difficulty=ItemDifficulty.INTRICATE), model_scale=scale
    )
    assert (
        f'<span class="model-picker" data-model="{choice.model}" '
        f'data-effort="{choice.effort}"'
    ) in output
    assert f"{choice.label} ▾</button>" in output
    assert (
        f'data-model="{choice.model}" data-effort="{choice.effort}" '
        'onclick="planPageSelectModel(event, this)" '
        'class="model-picker-option-selected"'
    ) in output
    assert output.count(' class="model-picker-option-selected"') == 1


def test_render_preselects_the_owners_own_scale_over_every_shipped_one(
    own_scale: OwnScale,
):
    """
    With a table of their own the picker holds its choice and offers it as one more
    option, the only one selected.
    """
    choice = own_scale.choices[ItemDifficulty.INTRICATE]
    output = render_item_page(
        item("a", ItemStatus.NOT_STARTED, difficulty=ItemDifficulty.INTRICATE),
        model_scale=own_scale,
    )
    assert (
        f'<span class="model-picker" data-model="{choice.model}" '
        f'data-effort="{choice.effort}"'
    ) in output
    assert (
        f'data-model="{choice.model}" data-effort="{choice.effort}" '
        'onclick="planPageSelectModel(event, this)" '
        f'class="model-picker-option-selected" tabindex="0">{own_scale.label}: '
    ) in output
    assert output.count(' class="model-picker-option-selected"') == 1


def test_render_offers_no_model_picker_for_an_item_whose_difficulty_was_never_judged():
    """
    Without a difficulty no scale has a choice to offer, so only the button is shown.
    """
    output = render_item_page(item("a", ItemStatus.NOT_STARTED))
    assert 'class="model-picker"' not in output
    assert 'class="action-button"' in output
