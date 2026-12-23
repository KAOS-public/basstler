"""
Count what the blind readers accepted and which later edits the mined rules make.

``python count_answers.py`` prints one line per rule read, then the later edits.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from basstler.text_file import TextFile

RESULTS = Path(__file__).resolve().parents[1] / "results"
"""
The directory of the committed results.
"""

READERS = (1, 2, 3)
"""
The numbers of the readers, two of whom decide.
"""


def accepted_counts(*, shown_path: Path) -> dict[str, str]:
    """
    :param shown_path: The file of the changes of one rule the readers were shown.
    :return: How many right and how many wrong changes two readers accepted.
    """
    shown = json.loads(TextFile(path=shown_path).read())["shown"]
    votes: Counter[int] = Counter()
    for reader in READERS:
        answers = json.loads(
            TextFile(path=shown_path.with_suffix(f".reader-{reader}.json")).read()
        )
        votes.update(answer["number"] for answer in answers if answer["accept"])
    counts = {}
    for is_wrong, name in ((False, "right"), (True, "wrong")):
        numbers = [
            number
            for number, change in enumerate(shown, start=1)
            if change["is_wrong"] is is_wrong
        ]
        accepted = sum(votes[number] >= 2 for number in numbers)
        counts[name] = f"{accepted}/{len(numbers)}"
    return counts


if __name__ == "__main__":
    for path in sorted((RESULTS / "readers").glob("group-??.json")):
        print(path.stem, accepted_counts(shown_path=path))
    groups = json.loads(TextFile(path=RESULTS / "groups.json").read())["groups"]
    later = [edit for group in groups for edit in group["later"]]
    same_commit = sum(
        edit["commit"] in {taught["commit"] for taught in group["learned_from"]}
        for group in groups
        for edit in group["later"]
    )
    print("later edits", len(later), Counter(edit["outcome"] for edit in later))
    print("in a commit the rule was learned from", same_commit)
    print("by pull request", Counter(edit["pull_request"] for edit in later))
