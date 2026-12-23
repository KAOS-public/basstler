"""Times are whole minutes counted from the beginning of day 0."""

DAY = 1440
WEEK_DAYS = 7


def day_of(time):
    return time // DAY


def week_of(time):
    return day_of(time) // WEEK_DAYS
