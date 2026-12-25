"""
Tests for the daily page's part about its reader: what was needed, the finding of the
week and the settings.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Locator, expect

from .fake_database import Collection, FakeDatabase
from .trial_page import ButtonName, Device, PagePart, TrialPage

NOT_CONFIRMED = "recommended value, not confirmed"
"""
What stands at a setting nobody has confirmed.
"""

TOOLS_MOST = "tools_most_share"
"""
The sample setting that is not confirmed.
"""


def open_you(page: TrialPage) -> TrialPage:
    """
    :return: The page, loaded and showing the part about its reader.
    """
    page.load()
    page.open_part(part=PagePart.YOU)
    return page


# %% what was needed


def test_a_problem_says_on_how_many_days_it_was_met(daily_page: TrialPage):
    """
    How often it stopped the work stands apart, and what it is not is said once.
    """
    open_you(daily_page)

    counts = daily_page.page.locator("#need-count-entries > li")

    expect(counts).to_contain_text(["Finding the salt", "Knowing when the bread"])
    expect(counts.first).to_contain_text(
        "Met on 4 days, 10 February to 2 March. It stopped your work 2 times and"
        " would have helped 1 time."
    )
    expect(counts.nth(1)).to_contain_text(
        "Met on 1 day, 27 February. It never stopped your work and would have helped"
        " 1 time."
    )
    expect(daily_page.page.get_by_text("It is not a score")).to_have_count(1)


def test_a_problem_shows_the_readers_words_and_the_work_on_it(daily_page: TrialPage):
    """
    A problem nobody works on says so, and one whose work was not looked up says
    nothing.
    """
    problems = daily_page.database.documents(collection=Collection.NEED_COUNTS)
    problems["need-timer"]["openWork"] = []
    problems["need-oven"] = {**problems["need-timer"], "order": 3}
    del problems["need-oven"]["openWork"]
    daily_page.load()
    open_you(daily_page)
    counts = daily_page.page.locator("#need-count-entries > li")
    count = daily_page.database.documents(collection=Collection.NEED_COUNTS)[
        "need-salt"
    ]

    expect(counts.first).to_contain_text(count["wordsShown"])
    expect(counts.first).to_contain_text("You had a solution in mind 1 time.")
    (work,) = count["openWork"]
    link = counts.first.get_by_role("link", name=work["title"])
    expect(link).to_have_attribute("href", work["url"])
    expect(counts.nth(1)).to_contain_text("No open work is about it.")
    expect(counts.nth(2)).not_to_contain_text("pen work")


# %% the finding of the week


def finding(page: TrialPage) -> Locator:
    """
    :return: The section holding the newest finding.
    """
    return page.section(name="How you work")


def test_the_newest_finding_says_how_sure_it_is(daily_page: TrialPage):
    """
    Its evidence is folded away, and the earlier one below it.
    """
    open_you(daily_page)
    stored = daily_page.database.documents(collection=Collection.FINDINGS)
    newest = stored["finding-new"]

    expect(finding(daily_page).locator("#finding-holder h3")).to_have_text(
        newest["title"]
    )
    expect(finding(daily_page)).to_contain_text("counted, not guessed · fairly sure")
    expect(finding(daily_page)).to_contain_text(newest["tryThis"])
    expect(finding(daily_page).get_by_text(newest["evidence"])).to_be_hidden()
    finding(daily_page).get_by_text("What this is based on").first.click()
    expect(finding(daily_page).get_by_text(newest["evidence"])).to_be_visible()
    finding(daily_page).get_by_text("Earlier (1)").click()
    expect(daily_page.page.locator("#finding-earlier > li")).to_contain_text(
        stored["finding-old"]["title"]
    )


def test_a_finding_links_the_work_to_try_it_on(daily_page: TrialPage):
    """
    The links stand in the finding itself.
    """
    stored = daily_page.database.documents(collection=Collection.FINDINGS)
    url = "https://github.com/owner/kitchen/pull/3"
    stored["finding-new"]["links"] = [
        {"kind": "pull_request", "title": "Soak the pans", "url": url}
    ]
    open_you(daily_page)

    expect(
        finding(daily_page).get_by_role("link", name="Soak the pans")
    ).to_have_attribute("href", url)


@pytest.mark.parametrize(
    ("name", "answer"),
    [
        ("That is right", "right"),
        ("That is wrong", "wrong"),
        ("I will try it", "try_it"),
    ],
)
def test_a_finding_is_answered_with_one_tap(
    daily_page: TrialPage, name: str, answer: str
):
    """
    A note may follow, and an undo marks the answer as taken back.
    """
    open_you(daily_page)
    button = finding(daily_page).get_by_role("button", name=name)

    button.click()
    expect(finding(daily_page)).to_contain_text(f"Saved: {name}")
    note = finding(daily_page).get_by_label("Note (optional)")
    note.fill("only in winter")
    note.blur()
    daily_page.wait_for_writes(count=2)
    stored = daily_page.database.documents(collection=Collection.FINDING_ANSWERS)
    assert stored.keys() == {"finding-new"}
    assert daily_page.database.only_document(collection=Collection.FINDING_ANSWERS) == {
        "answer": answer,
        "note": "only in winter",
    }

    daily_page.wait_out_second_tap()
    finding(daily_page).get_by_role("button", name=ButtonName.UNDO).click()
    expect(button).to_have_attribute("aria-pressed", "false")
    daily_page.wait_for_writes(count=3)
    assert stored.keys() == {"finding-new"}
    assert daily_page.database.only_document(collection=Collection.FINDING_ANSWERS) == {
        "answer": answer,
        "note": "only in winter",
        "undone": True,
    }


# %% settings


def setting(page: TrialPage, *, number: int = 0) -> Locator:
    """
    :return: One of the settings.
    """
    return page.page.locator("#setting-entries > li").nth(number)


def test_a_setting_nobody_confirmed_says_so_until_a_tap(daily_page: TrialPage):
    """
    The value in use is confirmed by tapping it, and only then counts as chosen.
    """
    open_you(daily_page)
    in_use = setting(daily_page).get_by_role("button", name="30%")
    expect(setting(daily_page)).to_contain_text(f"In use: 30%, {NOT_CONFIRMED}")
    expect(in_use).to_have_attribute("aria-pressed", "false")
    expect(setting(daily_page, number=1)).to_contain_text("In use: 5, confirmed")
    expect(setting(daily_page, number=1)).not_to_contain_text(NOT_CONFIRMED)

    in_use.click()

    expect(in_use).to_have_attribute("aria-pressed", "true")
    expect(setting(daily_page)).not_to_contain_text(NOT_CONFIRMED)
    expect(setting(daily_page)).to_contain_text(
        "Saved: 30%. It counts from the next list."
    )
    daily_page.wait_for_writes(count=1)
    answers = daily_page.database.documents(collection=Collection.SETTING_ANSWERS)
    assert answers[TOOLS_MOST]["value"] == 0.3
    assert set(answers[TOOLS_MOST]) == {"value", "at", "changedAt"}


def test_a_changed_setting_can_be_changed_again_and_taken_back(daily_page: TrialPage):
    """
    After the undo the value in use is the only one.
    """
    open_you(daily_page)
    setting(daily_page).get_by_role("button", name="20%").click()
    daily_page.wait_for_writes(count=1)
    setting(daily_page).get_by_role("button", name="40%").click()
    daily_page.wait_for_writes(count=2)
    only = daily_page.database.only_document
    assert only(collection=Collection.SETTING_ANSWERS) == {"value": 0.4}

    daily_page.wait_out_second_tap()
    setting(daily_page).get_by_role("button", name=ButtonName.UNDO).click()

    expect(setting(daily_page)).to_contain_text(NOT_CONFIRMED)
    daily_page.wait_for_writes(count=3)
    assert only(collection=Collection.SETTING_ANSWERS) == {"value": 0.4, "undone": True}


def test_a_chosen_value_the_list_already_uses_is_simply_in_use(daily_page: TrialPage):
    """
    Once a list was made with it, there is nothing left to take back.
    """
    settings = daily_page.database.documents(collection=Collection.SETTINGS)
    settings[TOOLS_MOST] |= {"value": 0.4, "confirmed": True}
    answers = daily_page.database.documents(collection=Collection.SETTING_ANSWERS)
    answers[TOOLS_MOST] = {"value": 0.4, "at": "2031-03-04T03:00:00.000Z"}
    open_you(daily_page)

    expect(setting(daily_page)).to_contain_text("In use: 40%, confirmed")
    expect(
        setting(daily_page).get_by_role("button", name=ButtonName.UNDO)
    ).to_be_hidden()


def test_two_devices_choosing_a_setting_leave_the_later_value(
    device: Device, other_device: Device
):
    """
    The setting's own name is its answer's.
    """
    device.database.answer_everything_from(other=FakeDatabase.with_daily_samples())
    phone, computer = (open_you(each.new_tab()) for each in (device, other_device))
    setting(computer).get_by_role("button", name="20%").click()
    computer.wait_for_writes(count=1)

    setting(phone).get_by_role("button", name="40%").click()
    phone.wait_for_writes(count=2)

    assert phone.database.only_document(collection=Collection.SETTING_ANSWERS) == {
        "value": 0.4
    }


# %% where a count comes from


def test_a_count_names_its_source_and_is_never_added(further_page: TrialPage):
    """
    Reviews, chats and the page itself are different bases.
    """
    open_you(further_page)
    counts = further_page.page.locator("#need-count-entries > li .card-kind")

    expect(counts).to_have_text(["From your reviews", "From this page"])
    expect(
        further_page.page.get_by_text("Their numbers cannot be compared or added.")
    ).to_be_visible()


def test_a_count_does_not_claim_that_nothing_was_stopped(daily_page: TrialPage):
    """
    Where its source does not tell whether the work was.
    """
    counts = daily_page.database.documents(collection=Collection.NEED_COUNTS).values()
    for count in counts:
        del count["stopped"]
    open_you(daily_page)

    entries = daily_page.page.locator("#need-count-entries")

    expect(entries).to_contain_text("Named on 4 days, 10 February to 2 March.")
    expect(entries).not_to_contain_text("stopped your work")


def test_a_count_without_a_source_names_none(daily_page: TrialPage):
    """
    Nothing is said about sources where the data does not tell them.
    """
    open_you(daily_page)

    expect(
        daily_page.page.locator("#need-count-entries > li .card-kind")
    ).to_have_count(0)
    expect(daily_page.page.locator("#need-counts-sources")).to_be_hidden()
