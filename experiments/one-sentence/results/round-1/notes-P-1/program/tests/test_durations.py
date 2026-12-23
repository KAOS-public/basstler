import pytest

from durations import format_duration


@pytest.mark.parametrize(
    "duration, text",
    [
        (1, "1 min"),
        (59, "59 min"),
        (60, "1 h"),
        (65, "1 h 5 min"),
        (1500, "25 h"),
    ],
)
def test_format_duration(duration, text):
    assert format_duration(duration) == text
