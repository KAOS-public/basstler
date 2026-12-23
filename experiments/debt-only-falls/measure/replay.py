"""
Compare merged pull requests with their first parent and record what each did to the
debt: ``replay.py <records.jsonl> tuning|held-out [<how many, newest first>]``.
"""

from __future__ import annotations

import sys
from pathlib import Path

from basstler.code_rules.debt.history import DebtHistory
from basstler.code_rules.debt.record import DebtRecordFile
from basstler.code_rules.debt.scan import RuleChecks
from basstler.git.commands import GitCommandRunner

FIRST_HELD_OUT = 498
"""
The lowest pull request number of the held-out set.
"""

LAST_HELD_OUT = 560
"""
Its highest.
"""

MECHANICAL = 523
"""
The pull request reported on its own, replayed last because it is the slowest.
"""

FIRST_HELD_OUT_MERGE = "f3b4e95c06d17d18f497271ba0d41382bce6529e"
"""
The merge of #499, the first held-out one on main.
"""

LAST_HELD_OUT_MERGE = "f5622eafe2d728d18bdaadb458cf2bca61564c58"
"""
The merge of #560, where the replayed history ends.
"""

# %% the replay

if __name__ == "__main__":
    record_path, wanted_set, *limit = sys.argv[1:]
    history = DebtHistory(
        git=GitCommandRunner(working_directory=Path.cwd()),
        checks=RuleChecks.from_project(project_root=Path.cwd()),
    )
    if wanted_set == "tuning":
        commits = history.commits(branch=f"{FIRST_HELD_OUT_MERGE}^1")
    else:
        commits = [
            commit
            for commit in history.commits(branch=LAST_HELD_OUT_MERGE)
            if FIRST_HELD_OUT <= (commit.pull_request_number or 0) <= LAST_HELD_OUT
        ]
        commits.sort(key=lambda commit: commit.pull_request_number == MECHANICAL)
    if limit:
        commits = commits[-int(limit[0]) :]
    record_file = DebtRecordFile(path=Path(record_path))
    known = {record.commit: record for record in record_file.read()}
    for record in history.records(
        commits=[commit for commit in commits if commit.commit not in known]
    ):
        known[record.commit] = record
        record_file.write(records=list(known.values()))
        print(
            record.pull_request_number,
            f"{record.seconds}s +{len(record.added)} -{len(record.removed)}"
            f" left {len(record.left_in_touched_definitions)}",
            flush=True,
        )
