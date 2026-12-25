"""Among jobs of equal priority, the longest remaining chain goes first."""

import pytest

from test_plan import assert_plan


@pytest.mark.parametrize(
    "text, expected_plan",
    [
        ("sweep 25\nbuild 10\npaint 20 build\n",
         "0 10 build\n10 35 sweep\n35 55 paint\n"),
        # The whole chain counts, not only the direct followers.
        ("a 5\nb 1\nc 1 b\nd 9 c\n",
         "0 1 b\n1 2 c\n2 11 d\n11 16 a\n"),
        # Only the longest chain counts, not the sum of all followers.
        ("a 1\nb 1 a\nc 1 a\nd 1 a\ne 3\n",
         "0 3 e\n3 4 a\n4 5 b\n5 6 c\n6 7 d\n"),
        # Equal chains of unequal jobs: the order of the text.
        ("a 3\nb 1\nc 2 b\n", "0 3 a\n3 4 b\n4 6 c\n"),
        ("b 1\nc 2 b\na 3\n", "0 1 b\n1 4 a\n4 6 c\n"),
        # A higher priority goes before a longer chain.
        ("a 9\nb 1 prio=6\n", "0 1 b\n1 10 a\n"),
        # Settings of the following jobs do not change the number.
        ("a 5\nb 1\nc 9 b prio=0 due=1\n",
         "0 1 b\n1 6 a\n6 15 c late 14\n"),
        ("a 5\nb 1\nc 9 b after=100\n", "0 1 b\n1 6 a\n100 109 c\n"),
    ],
)
def test_plan_by_remaining_chain(text, expected_plan):
    assert_plan(text, expected_plan)


def test_longest_chain_goes_to_the_first_worker_who_can():
    assert_plan("@worker A\n@worker B x\na 1\nb 2 needs=x\nc 3\n",
                "0 3 c A\n0 2 b B\n2 3 a B\n")
