"""Count the recorded mistakes that an open-point line names, and the lines a person reads for each."""

import json
from collections import Counter
from pathlib import Path

FOLDER = Path(__file__).parent


def read(name: str) -> list[dict]:
    """
    :param name: A file of this folder with one JSON object per line.
    :return: Its objects.
    """
    return [json.loads(line) for line in (FOLDER / name).read_text(encoding="utf-8").splitlines()]


def main() -> None:
    """Print the counts, and stop if a line is given to a mistake of another run or an earlier step."""
    runs = {code: Path(path) for code, path in json.loads((FOLDER / "runs.json").read_text(encoding="utf-8")).items()}
    marks = {mark["id"]: mark for mark in read("marks.jsonl")}
    lines = {line["id"]: line | marks[line["id"]] for line in read("lines.jsonl")}
    mistakes = read("mistakes.jsonl")
    source = {code: path.parts[0] for code, path in runs.items()}
    flagged = {number for number, line in lines.items() if line["agrees"] in ("no", "unsure")}
    for mistake in mistakes:
        for number in mistake["lines"]:
            assert runs[lines[number]["run"]].name == mistake["run"] and lines[number]["step"] >= mistake["step"], mistake
    print("marks:", dict(Counter((line["answer"], line["agrees"]) for line in lines.values())))
    for name in ("one-sentence", "many-changes", "both"):
        chosen = [m for m in mistakes if name in ("both", m["source"])]
        read_lines = [n for n, line in lines.items() if name in ("both", source[line["run"]])]
        named = [m for m in chosen if m["lines"]]
        caught = [m for m in named if flagged & set(m["lines"])]
        at_once = [m for m in named if any(lines[n]["step"] == m["step"] for n in m["lines"])]
        marked = flagged & set(read_lines)
        used = marked & {n for m in chosen for n in m["lines"]}
        print(
            f"{name}: {len(chosen)} mistakes, {len(named)} named, {len(caught)} caught, {len(at_once)} named at the step of the mistake; "
            f"{len(read_lines)} lines, {len(read_lines) / len(named):.1f} for each named mistake; "
            f"{len(marked)} marked no or unsure ({sum(lines[n]['agrees'] == 'no' for n in marked)} no), {len(used)} of them about a mistake"
        )
    print("marked but about no recorded mistake:", *sorted(flagged - {n for m in mistakes for n in m["lines"]}))


if __name__ == "__main__":
    main()
