"""Grades what each run did, without telling the grader which arm it was.

Usage: grade.py CASES_FILE FOLDERS LIBRARIES WORK RUNS_FOLDER GRADES_FOLDER HIDDEN FOREIGN_FILE PARALLEL

First every edit is judged by a run that sees no reviewer's comment, then another run that sees no verdict says which comments
the edits meet. The comments of the pull request stand in one shuffled list with as many of other pull requests of the project.
The model is read from ``REVIEW_MODEL``.
"""

from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from headless_agent import HERE, run

PROMPTS = HERE.parent / "prompts"
"""The folder of the prompts."""

EDITS = {
    "type": "object", "required": ["edits"], "properties": {"edits": {"type": "array", "items": {
        "type": "object", "required": ["edit", "place", "kind", "verdict", "reason"], "properties": {
            "edit": {"type": "string"}, "place": {"type": "string"}, "kind": {"enum": ["code", "test", "text"]},
            "verdict": {"enum": ["useful", "needless", "wrong"]}, "reason": {"type": "string"}}}}},
}  # fmt: skip
"""The form of the judgement of the edits."""

MATCHES = {
    "type": "object", "required": ["points"], "properties": {"points": {"type": "array", "items": {
        "type": "object", "required": ["number", "met", "by", "reason"], "properties": {
            "number": {"type": "integer"}, "met": {"enum": ["yes", "partly", "no"]},
            "by": {"type": "array", "items": {"type": "integer"}}, "reason": {"type": "string"}}}}},
}  # fmt: skip
"""The form of the comparison with the comments."""

MOST_CHARACTERS = 60_000
"""How much of a difference is shown."""


class NoAnswer(Exception):
    """A grader was cut off or gave no list; the grade is missing and is made at the next start."""


def answered(outcome: dict) -> dict:
    """:return: The answer of a grader."""
    answer = outcome["answer"] or {}
    if not answer.get("structured_output"):
        raise NoAnswer(str(answer.get("result"))[:300])
    return answer


def judge_edits(case: dict, outcome: dict, places: dict[str, Path]) -> dict:
    """:return: The edits of a run with a verdict for each, from a run that can read the changed project."""
    folder = places["work"] / f"grade-{case['key']}-{outcome['arm']}"
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(places["folders"] / case["key"], folder, symlinks=True)
    change = subprocess.run(["git", "-C", str(folder), "diff", "HEAD~1", "HEAD"], capture_output=True, encoding="utf-8", errors="replace").stdout  # fmt: skip
    subprocess.run(["git", "-C", str(folder), "apply", "--whitespace=nowarn", "-"], input=outcome["edits"], encoding="utf-8", check=True)  # fmt: skip
    prompt = (PROMPTS / "grade-edits.md").read_text(encoding="utf-8").format(
        title=case["title"], messages=case["messages"].strip()[:3000], change=change[:MOST_CHARACTERS],
        edits=outcome["edits"][:MOST_CHARACTERS],
    )  # fmt: skip
    answer = run(
        prompt, folder, os.environ["REVIEW_MODEL"], tools="Read,Grep,Glob", schema=EDITS,
        prefix=(str(HERE / "apart.sh"), str(folder), str(places["libraries"] / case["key"]), str(places["hidden"])),
    )  # fmt: skip
    shutil.rmtree(folder)
    return answer


def shown_comment(number: int, comment: dict) -> str:
    """:return: A comment as the grader sees it."""
    hunk = "\n".join(comment["diff_hunk"].split("\n")[-8:])
    return f"## Point {number}, on the last line of this piece of `{comment['path']}`\n{hunk}\n\nCOMMENT: {comment['body'][:1200]}\nIN SHORT: {comment['point']}"


def match_comments(entries: list[str], comments: list[dict], edits: str | None) -> dict:
    """:return: Which comments the entries meet.

    :param edits: The difference, or nothing when the entries are findings that changed no code.
    """
    fixed = edits is not None
    prompt = (PROMPTS / "match-comments.md").read_text(encoding="utf-8").format(
        intro="Before review, an author changed a pull request once more. Below is the list of these edits." if fixed
        else "Before review, an author listed what is wrong with a pull request. Below is that list.",
        entries="\n".join(f"{n}. {one}" for n, one in enumerate(entries, 1)) or "(nothing)",
        difference=f"\nTHE EDITS THEMSELVES\n{edits[:MOST_CHARACTERS]}\n" if fixed else "",
        comments="\n\n".join(shown_comment(n, one) for n, one in enumerate(comments, 1)),
        yes="the edits already do what the point asks for, or remove its cause in another way, so the reviewer would not need to raise it."
        if fixed else "an entry names the same problem at the same place, so the author would know what the reviewer asks for.",
        partly="the edits do a part of what the point asks for." if fixed else "an entry names a part of the problem.",
    )  # fmt: skip
    return run(prompt, Path("/work/empty"), os.environ["REVIEW_MODEL"], schema=MATCHES)


def grade(
    case: dict, arm: str, foreign: list[dict], places: dict[str, Path]
) -> tuple | None:
    """:return: What to print about one graded run, or nothing when there is nothing to grade."""
    name = f"{case['key']}-{arm}"
    source, target = places["runs"] / f"{name}.json", places["grades"] / f"{name}.json"
    if target.exists() or not source.exists():
        return None
    outcome = json.loads(source.read_text(encoding="utf-8"))
    dollars, judged = 0.0, []
    if arm == "B":
        given = (outcome["answer"] or {}).get("structured_output") or {"findings": []}
        found = given["findings"]
        entries = [f"{one['file']}:{one['line']}: {one['finding']}" for one in found]
    else:
        if outcome["edits"].strip():
            answer = answered(judge_edits(case, outcome, places))
            judged = answer["structured_output"]["edits"]
            dollars += answer["total_cost_usd"]
        entries = [f"{one['place']}: {one['edit']}" for one in judged]
    listed = [one | {"own": True} for one in case["comments"]] + [
        one | {"own": False} for one in foreign
    ]
    random.Random(f"{name}").shuffle(listed)
    matched = []
    if entries:
        answer = answered(
            match_comments(entries, listed, None if arm == "B" else outcome["edits"])
        )
        matched = answer["structured_output"]["points"]
        dollars += answer["total_cost_usd"]
    by_number = {one["number"]: one for one in matched}
    points = [
        {
            "comment_id": one["comment_id"], "own": one["own"],
            **{key: by_number.get(n, {"met": "no", "by": [], "reason": "nothing was changed or listed"})[key] for key in ("met", "by", "reason")},
        }
        for n, one in enumerate(listed, 1)
    ]  # fmt: skip
    target.write_text(
        json.dumps(
            {
                "case": case["key"],
                "arm": arm,
                "entries": judged or entries,
                "points": points,
                "dollars": round(dollars, 4),
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    met = [(one["own"], one["met"]) for one in points if one["met"] != "no"]
    return name, len(entries), met, round(dollars, 3)


def main() -> None:
    """Grades every finished run that has no grade yet."""
    names = ("cases", "folders", "libraries", "work", "runs", "grades", "hidden")
    places = {
        name: Path(value).resolve()
        for name, value in zip(names, sys.argv[1:8], strict=True)
    }
    foreign = json.loads(Path(sys.argv[8]).read_text(encoding="utf-8"))
    places["grades"].mkdir(parents=True, exist_ok=True)
    cases = json.loads(places["cases"].read_text(encoding="utf-8"))
    jobs = [(case, arm) for case in cases for arm in "SRB"]
    with ThreadPoolExecutor(int(sys.argv[9])) as pool:
        for line in pool.map(
            lambda job: grade(*job, foreign[job[0]["key"]], places), jobs
        ):
            if line:
                print(*line, flush=True)


if __name__ == "__main__":
    main()
