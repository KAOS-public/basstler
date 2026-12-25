"""Among jobs of equal priority, the greatest remaining chain goes first."""

from running import assert_output, assert_plan, run


def test_example():
    assert_plan("sweep 25\nbuild 10\npaint 20 build\n",
                "0 10 build", "10 35 sweep", "35 55 paint")


def test_only_the_greatest_following_chain_counts():
    # a has 1 + 5 + 5 behind it in two branches, b has 1 + 6 in one.
    assert_plan("a 1\nb 1\nc 5 a\nd 5 a\ne 6 b\n",
                "0 1 b", "1 2 a", "2 8 e", "8 13 c", "13 18 d")


def test_the_whole_chain_counts_not_only_the_next_job():
    assert_plan("a 1\nb 1\nc 5 a\nd 2 b\ne 9 d\n",
                "0 1 b", "1 3 d", "3 12 e", "12 13 a", "13 18 c")


def test_equal_chains_keep_the_order_of_the_text():
    assert_plan("a 2\nb 5\nc 3 a\n", "0 2 a", "2 7 b", "7 10 c")


def test_higher_priority_goes_before_a_longer_chain():
    assert_plan("a 9\nb 1 prio=6\n", "0 1 b", "1 10 a")


def test_settings_of_followers_have_no_influence():
    text = ("@worker w x\n"
            "a 5\nb 1\nc 9 b prio=0 after=50 due=1 needs=x\n")
    assert_plan(text, "0 1 b w", "1 6 a w", "50 59 c w late 58")


def test_longest_chain_gets_the_first_worker():
    assert_output(run("a 1\nb 2\n", "plan", "--workers", "2"),
                  "0 2 b 1", "0 1 a 2")


def test_a_waiting_skilled_job_lets_a_shorter_chain_start():
    assert_plan("@worker A x\n@worker B\n"
                "a 5 needs=x\nb 9 needs=x\nc 1\n",
                "0 9 b A", "0 1 c B", "9 14 a A")


def test_summary_follows_the_new_order():
    # In the order of the text, the end would be 21.
    assert_output(run("a 10\nb 1\nc 10 b\n", "summary", "--workers", "2"),
                  "jobs 3", "end 11", "work 21",
                  "worker 1 busy 11 idle 0", "worker 2 busy 10 idle 1",
                  "late 0")
