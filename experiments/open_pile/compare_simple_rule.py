"""
Compare the sorted pile with the simple rule "opened more than 14 days ago: close", and
count the chains the waiting pull requests hang on.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from basstler.open_pull_requests.groups import PileGroup, SortedPullRequest
from basstler.text_file import TextFile


def main() -> None:
    """
    Print both counts.
    """
    pile = json.loads(TextFile(path=Path(__file__).parent / "data/pile.json").read())
    read_at = datetime.fromisoformat(pile["read_at"])
    sorted_ones = [
        SortedPullRequest.from_json(data=entry) for entry in pile["pull_requests"]
    ]
    print(f"{len(sorted_ones)} open, {sum(o.line_count for o in sorted_ones):,} lines")
    old = [one for one in sorted_ones if read_at - one.created_at > timedelta(days=14)]
    print(
        f"The simple rule closes {len(old)}, {sum(o.line_count for o in old):,} lines"
    )
    for group, count in Counter(one.group for one in old).most_common():
        print(f"  {group}: {count}")
    by_number = {one.number: one for one in sorted_ones}
    ends = Counter(one.waits_for[-1] for one in sorted_ones if one.waits_for)
    print(f"{ends.total()} pull requests stand on {len(ends)} others")
    for number, count in ends.most_common():
        print(f"  #{number} ({by_number[number].group}): {count}")
    waiting = sum(one.group is PileGroup.WAITS for one in sorted_ones)
    print(f"{waiting} are in the group that waits")


if __name__ == "__main__":
    main()
