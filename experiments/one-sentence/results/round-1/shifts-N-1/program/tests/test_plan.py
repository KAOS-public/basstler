from jobs import parse_jobs
from plan import format_plan, plan_jobs
from workers import numbered_workers


def planned(text):
    return format_plan(plan_jobs(parse_jobs(text)))


def test_dependency_on_a_later_line_goes_first():
    assert planned("paint 20 build\nbuild 30") == "0 30 build\n30 50 paint\n"


def test_independent_jobs_keep_text_order():
    assert planned("b 2\na 2\nc 2") == "0 2 b\n2 4 a\n4 6 c\n"


def test_earliest_ready_job_is_taken_whenever_the_worker_is_free():
    # Once `base` is done, `top` stands before `other` in the text.
    text = "top 1 base\nbase 2\nother 1"
    assert planned(text) == "0 2 base\n2 3 top\n3 4 other\n"


def test_job_waits_for_all_its_dependencies():
    text = "c 1 a b\na 2\nb 2"
    assert planned(text) == "0 2 a\n2 4 b\n4 5 c\n"


def test_empty_text_gives_no_lines():
    assert planned("") == ""


def planned_for(workers, text):
    slots = plan_jobs(parse_jobs(text), numbered_workers(workers))
    return format_plan(slots, [str(n) for n in range(1, workers + 1)])


def test_jobs_go_to_the_lowest_numbered_free_workers():
    assert planned_for(3, "a 2\nb 1") == "0 2 a 1\n0 1 b 2\n"


def test_all_jobs_ending_at_a_minute_are_finished_before_any_starts():
    # `c` needs both, and worker 1 is free again, though worker 2 ended too.
    text = "a 2\nb 2\nc 1 a b\nd 1"
    assert planned_for(2, text) == "0 2 a 1\n0 2 b 2\n2 3 c 1\n2 3 d 2\n"


def test_first_job_in_the_text_goes_first_once_it_can_start():
    text = "top 1 base\nbase 2\nlong 3\nother 1"
    expected = "0 2 base 1\n0 3 long 2\n2 3 top 1\n3 4 other 1\n"
    assert planned_for(2, text) == expected


def test_jobs_starting_together_are_printed_in_worker_order():
    # Worker 2 is free before worker 1, but both get their next job at once.
    text = "a 3\nb 1\nc 2 b\nd 1 a c\ne 1 a c"
    expected = "0 3 a 1\n0 1 b 2\n1 3 c 2\n3 4 d 1\n3 4 e 2\n"
    assert planned_for(2, text) == expected


def test_worker_waits_while_no_job_can_start():
    assert planned_for(2, "a 2\nb 1 a") == "0 2 a 1\n2 3 b 1\n"


def test_example_of_long_chains_first():
    text = "sweep 25\nbuild 10\npaint 20 build"
    assert planned(text) == "0 10 build\n10 35 sweep\n35 55 paint\n"


def test_remaining_chain_takes_the_longest_of_all_that_follow():
    # From `b`: 1 + 2 + 9 = 12, more than `a` with 11, though not by its sum
    # of all followers' lengths or by its direct followers.
    text = "a 11\nb 1\nc 2 b\nd 9 c\ne 3 b"
    assert planned(text).startswith("0 1 b\n1 12 a\n")


def test_followers_are_not_added_up_over_branches():
    # `b` is followed by two jobs, but its remaining chain is 6, not 11.
    text = "a 7\nb 1\nc 5 b\nd 5 b"
    assert planned(text).startswith("0 7 a\n7 8 b\n")


def test_priority_goes_before_the_remaining_chain():
    text = "long 50\nshort 1 prio=6"
    assert planned(text) == "0 1 short\n1 51 long\n"


def test_settings_of_followers_do_not_change_the_remaining_chain():
    text = "a 5\nb 1\nc 9 b prio=0 after=1h due=1"
    assert planned(text).startswith("0 1 b\n1 6 a\n")


def test_equal_remaining_chains_keep_text_order():
    text = "b 5\na 2\nc 3 a"
    assert planned(text) == "0 5 b\n5 7 a\n7 10 c\n"
