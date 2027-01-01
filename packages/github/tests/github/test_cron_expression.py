"""
Tests for the times a scheduled workflow starts at.
"""

from __future__ import annotations

import pytest

from basstler.github.cron_expression import CronExpression
from basstler.github.exceptions import InvalidCronExpression

# %% reading and writing


def test_each_field_of_the_text_is_read() -> None:
    """
    The fields come in the order cron gives them, however they are spaced.
    """
    assert CronExpression.parse(text="17  7-19 1,15 */2 MON-FRI") == CronExpression(
        minute="17",
        hour="7-19",
        day_of_month="1,15",
        month="*/2",
        day_of_week="MON-FRI",
    )


def test_an_expression_is_written_as_it_was_read() -> None:
    """
    A workflow's ``cron`` entry holds the text the times were read from.
    """
    text = "17 7-19 * * 1-5"

    assert str(CronExpression.parse(text=text)) == text


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("", id="nothing"),
        pytest.param("17 7 * *", id="a field too few"),
        pytest.param("0 17 7 * * 1", id="a field too many"),
        pytest.param('17 7 * * 1"', id="a character no field holds"),
    ],
)
def test_a_text_that_names_no_times_is_refused(text: str) -> None:
    """
    It would otherwise be written into a workflow GitHub does not start.
    """
    with pytest.raises(InvalidCronExpression):
        CronExpression.parse(text=text)
