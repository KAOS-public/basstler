"""
Prints a pull request as its actions and what is left to read.

``python show.py <directory of clones> <sample file> <directory of explanations> <pull
request>``, with the harmless-edits experiment's directory on the import path.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from basstler.text_file import UTF_8, TextFile

from sample import Sample
from semantic_diff.change import PythonChange
from semantic_diff.records import ExplainedPullRequest
from semantic_diff.version_store import VersionStore


def shown(explained: ExplainedPullRequest, change: PythonChange) -> str:
    """
    :param explained: The recorded actions of a pull request.
    :param change: Its changed files.
    :return: The actions with what they do to behaviour, the new definitions, the
        possible matches and the line diff that is left.
    """
    explanation = explained.found
    lines = [
        f"{index:3} {step.action.sentence}\n"
        f"      {step.judgement.effect}: {step.judgement.reason}"
        for index, step in enumerate(explanation.steps)
    ]
    lines += [f"  + {one.sentence}" for one in explained.new_definitions]
    lines += [
        f"  ? {one.before} may be {one.after}" for one in explanation.possible_matches
    ]
    reached = change.content(explanation.replay(change.base))
    with tempfile.TemporaryDirectory() as scratch:
        store = VersionStore.created_in(Path(scratch))
        rest = store.patch(store.tree(reached), store.tree(change.head_files))
    return "\n".join((*lines, rest.decode(UTF_8, "replace")))


if __name__ == "__main__":
    clones, sample_path, explanations = map(Path, sys.argv[1:4])
    sample = Sample.from_json(json.loads(TextFile(sample_path).read()))
    for pull_request in sample.pull_requests:
        if pull_request.identifier == sys.argv[4]:
            print(
                shown(
                    ExplainedPullRequest.read_from(
                        explanations, pull_request.identifier
                    ),
                    PythonChange(pull_request.commits(clones)),
                )
            )
