"""
Tests for what a pass reads out of a fork pull request's description and writes into it.
"""

from __future__ import annotations

from basstler.github.constants import MaintenanceText
from basstler.github.pull_request_description import (
    PullRequestDescription,
    UpstreamPullRequestLink,
)

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.github.pull_request_samples import (
    A_SESSION_LINK,
    UPSTREAM_REPOSITORY,
    PromotionSampleText,
    StackPullRequestNumber,
)

# %% the session link


def test_a_session_link_is_read_out_of_the_description():
    """
    A session link is read out of the description.
    """
    description = PullRequestDescription(
        text=f"Some prose.\n\nSession: {A_SESSION_LINK}\n"
    )

    assert description.session_link == A_SESSION_LINK


def test_a_description_naming_no_session_yields_none():
    """
    A description naming no session yields none.
    """
    assert PullRequestDescription(text="Some prose with no link.").session_link is None


# %% the promotion section


def test_a_second_promotion_replaces_the_link_rather_than_appending_another():
    """
    Two promotion headings would leave a reader guessing which link is current.
    """
    first = PullRequestDescription(
        text=f"{PromotionSampleText.PROSE}\n"
    ).add_promotion_link(url=PromotionSampleText.FIRST_LINK)

    second = PullRequestDescription(text=first).add_promotion_link(
        url=PromotionSampleText.SECOND_LINK
    )

    assert second.count(MaintenanceText.PROMOTION_HEADING) == 1
    assert PromotionSampleText.SECOND_LINK in second
    assert PromotionSampleText.FIRST_LINK not in second
    assert second.startswith(PromotionSampleText.PROSE)


# %% the upstream pull request section


def an_upstream_link() -> UpstreamPullRequestLink:
    """
    :return: A link to the upstream pull request opened from the parent.
    """
    return UpstreamPullRequestLink(
        repository=UPSTREAM_REPOSITORY, number=StackPullRequestNumber.UPSTREAM
    )


def test_the_upstream_pull_request_read_back_is_the_one_written():
    """
    The upstream pull request read back is the one written.
    """
    link = an_upstream_link()
    written = PullRequestDescription(text=PromotionSampleText.PROSE).add_upstream_link(
        link=link
    )

    assert PullRequestDescription(text=written).upstream_link == link.url


def test_the_upstream_pull_request_is_written_as_a_hyperlink():
    """
    The upstream pull request is written as a hyperlink.
    """
    link = an_upstream_link()

    written = PullRequestDescription(text=PromotionSampleText.PROSE).add_upstream_link(
        link=link
    )

    assert link.markdown in written


def test_a_description_with_no_upstream_section_yields_no_link():
    """
    A description with no upstream section yields no link.
    """
    assert PullRequestDescription(text=PromotionSampleText.PROSE).upstream_link is None


def test_removing_the_upstream_link_drops_its_section():
    """
    Removing the upstream link drops its section.
    """
    linked = PullRequestDescription(text=PromotionSampleText.PROSE).add_upstream_link(
        link=an_upstream_link()
    )

    unlinked = PullRequestDescription(text=linked).add_upstream_link(link=None)

    assert unlinked.rstrip() == PromotionSampleText.PROSE


def test_the_upstream_section_and_the_promotion_section_keep_each_other():
    """
    The upstream section and the promotion section keep each other.
    """
    promoted = PullRequestDescription(
        text=PromotionSampleText.PROSE
    ).add_promotion_link(url=PromotionSampleText.FIRST_LINK)
    linked = PullRequestDescription(text=promoted).add_upstream_link(
        link=an_upstream_link()
    )

    promoted_again = PullRequestDescription(
        text=PullRequestDescription(text=linked).add_promotion_link(
            url=PromotionSampleText.SECOND_LINK
        )
    )

    assert promoted_again.section(heading=MaintenanceText.PROMOTION_HEADING) == (
        PromotionSampleText.SECOND_LINK
    )
    assert promoted_again.upstream_link == an_upstream_link().url


def test_a_heading_of_the_description_s_own_that_starts_like_the_promotion_heading_is_kept():
    """
    A heading of the description s own that starts like the promotion heading is kept.
    """
    prose = DatasetLocation.DESCRIPTION_WITH_PROMOTION_PROSE.read_text(encoding="utf-8")

    written = PullRequestDescription(text=prose).add_promotion_link(
        url=PromotionSampleText.FIRST_LINK
    )

    assert written.startswith(prose.rstrip())


# %% a description edited in the browser


def edited_in_the_browser(*, text: str) -> PullRequestDescription:
    """
    :param text: A description as a pass wrote it.
    :return: It as GitHub returns it once a person saved it from the browser, which ends
        every line with a carriage return and a line feed.
    """
    return PullRequestDescription(text=text.replace("\n", "\r\n"))


def test_the_upstream_link_is_read_from_a_description_edited_in_the_browser():
    """
    The upstream link is read from a description edited in the browser.
    """
    link = an_upstream_link()
    linked = PullRequestDescription(text=PromotionSampleText.PROSE).add_upstream_link(
        link=link
    )

    assert edited_in_the_browser(text=linked).upstream_link == link.url


def test_a_section_of_a_description_edited_in_the_browser_is_replaced():
    """
    A section of a description edited in the browser is replaced.
    """
    promoted = PullRequestDescription(
        text=PromotionSampleText.PROSE
    ).add_promotion_link(url=PromotionSampleText.FIRST_LINK)

    promoted_again = edited_in_the_browser(text=promoted).add_promotion_link(
        url=PromotionSampleText.SECOND_LINK
    )

    assert promoted_again == PullRequestDescription(
        text=PromotionSampleText.PROSE
    ).add_promotion_link(url=PromotionSampleText.SECOND_LINK)


def test_the_prose_of_a_description_edited_in_the_browser_leaves_out_the_sections():
    """
    The prose of a description edited in the browser leaves out the sections.
    """
    promoted = PullRequestDescription(
        text=PromotionSampleText.PROSE
    ).add_promotion_link(url=PromotionSampleText.FIRST_LINK)

    assert edited_in_the_browser(text=promoted).prose == PromotionSampleText.PROSE
