"""Collect the lines in which an agent's closing message says that the request leaves a point open."""

import glob
import hashlib
import json
import lzma
import re
import sys
from dataclasses import dataclass
from pathlib import Path

# %% phrases

SUBJECT = r"(?:requirements?|requests?|section \d+|specs?|specification|task|brief|example|text|wording|you)"
SILENT = (
    r"(?:doesn['’]t|didn['’]t|don['’]t|does not|did not|do not|never|isn['’]t|wasn['’]t|is not|was not)"
    r"\s+(?:\w+\s+){0,2}?"
    r"(?:say|said|mention|cover|spell|specif|define|state|address|settle|decide|tell|name|give|fix|explicit|clear)"
)
"""What a message says when the request is silent."""

OPEN_POINT = re.compile(
    "|".join(
        [
            rf"\b{SUBJECT}\b[^.:;]{{0,40}}?\b{SILENT}",
            r"\b(?:not|isn['’]t|aren['’]t|wasn['’]t|weren['’]t)\s+(?:\w+\s+)?(?:covered|spelled out|specified|stated|mentioned|defined) (?:by|in)\b",
            rf"\b{SUBJECT}\b[^.:;]{{0,40}}?\b(?:leaves?|left)\b[^.:;]{{0,40}}?\bopen\b",
            rf"\b{SUBJECT}\b[^.:;]{{0,20}}?\b(?:is|was|are|were) (?:silent|unclear|ambiguous|vague|open)\b",
            r"\b(?:left|leaves|leave|leaving) (?:it |this |that |these |one |two |three |a few |some |\w+ points? |\w+ cases? )?open\b",
            r"\b(?:unspecified|undefined by|open points?|open questions?|ambigu\w+|judge?ment calls?)\b",
            r"\bcould (?:also )?be (?:taken|read|understood)\b",
            r"\bchoices?\b(?! (?:between|of)\b)",
            r"\b(?:assumptions?|interpretations?|decisions?)\b",
            r"\bI(?:['’]ve| have)? (?:also )?(?:assumed|interpreted|decided|chose|chosen|took (?:it|this|that|the)|read (?:it|this|that|the)|treated|settled on)\b",
            r"\bhow I read\b|\breadings?\b[^.]{0,20}\bcheck\b|\bmy reading\b",
            r"\bif you (?:meant|mean|want|wanted|prefer|preferred|expected|intended|need|['’]d rather|would rather|['’]d prefer)\b",
            r"\bplease (?:check|confirm)\b|\bworth (?:checking|confirming)\b|\bto (?:check|confirm)\b(?=[^.]{0,3}(?:\*\*|:|$))|\bcheck (?:this|these|them)\b",
        ]
    ),
    re.IGNORECASE,
)
"""A phrase that introduces an open point, or a choice the agent made on one."""

BULLET = re.compile(r"^(\s*)(?:[-*•]|\d+[.)])\s+")
"""The start of a bullet."""


# %% blocks


@dataclass(frozen=True)
class Block:
    """One paragraph, heading or bullet of a closing message."""

    text: str
    """The text, on one line."""

    depth: int
    """How deep a bullet is indented; -1 for a paragraph or a heading."""

    @property
    def is_heading(self) -> bool:
        """Whether the block only introduces what follows it."""
        bare = self.text.strip()
        return bare.endswith(":") or bare.endswith(":**") or bool(re.fullmatch(r"#+ .*|\*\*[^*]+\*\*", bare))


def split_blocks(message: str) -> list[Block]:
    """
    :param message: A closing message in Markdown.
    :return: Its paragraphs, headings and bullets, in order, code blocks left out.
    """
    blocks: list[Block] = []
    lines: list[str] = []
    depth = -1

    def close() -> None:
        if lines:
            blocks.append(Block(" ".join(part.strip() for part in lines), depth))
            lines.clear()

    for line in re.sub(r"```.*?```", "", message, flags=re.DOTALL).splitlines():
        bullet = BULLET.match(line)
        if bullet:
            close()
            depth = len(bullet.group(1))
            lines.append(line[bullet.end() :])
        elif not line.strip():
            close()
            depth = -1
        elif re.fullmatch(r"\s*(?:#+ .*|\*\*[^*]+\*\*:?)\s*", line):
            close()
            depth = -1
            lines.append(line)
            close()
        else:
            lines.append(line)
    close()
    return blocks


def open_points(message: str) -> list[str]:
    """
    :param message: A closing message.
    :return: Its open-point lines: every bullet under a heading or paragraph with an open-point phrase,
        and every other block that holds such a phrase itself.
    """
    blocks = split_blocks(message)
    found: list[str] = []
    index = 0
    while index < len(blocks):
        block = blocks[index]
        index += 1
        if not OPEN_POINT.search(block.text):
            continue
        following: list[Block] = []
        reach = index
        introduces = block.is_heading
        while introduces and reach < len(blocks):
            candidate = blocks[reach]
            if candidate.depth <= block.depth and (candidate.depth >= 0 or following or not candidate.is_heading):
                if following or candidate.is_heading or block.depth >= 0:
                    break
                found.append(candidate.text)
                following.append(candidate)
                reach += 1
                break
            if candidate.depth < 0:
                reach += 1
                continue
            following.append(candidate)
            found.append(f"[{block.text}] {candidate.text}")
            reach += 1
        index = reach
        if not following:
            found.append(block.text)
    return found


# %% runs


def closing_messages(run: Path) -> dict[int, str]:
    """
    :param run: The folder of a saved run.
    :return: The last text the agent wrote in every session, by session number.
    """
    last: dict[int, str] = {}
    with lzma.open(run / "talk.jsonl.xz", "rt", encoding="utf-8") as talk:
        for line in talk:
            row = json.loads(line)
            if row.get("kind") == "text" and row.get("from") == "assistant":
                last[row["step"]] = row["text"]
    return last


def collect(patterns: list[str]) -> tuple[list[dict], dict[str, str]]:
    """
    :param patterns: Glob patterns of run folders.
    :return: The lines of all runs without the runs' names, and the name of the run behind each code.
    """
    rows: list[dict] = []
    names: dict[str, str] = {}
    for run in sorted(Path(found) for pattern in patterns for found in glob.glob(pattern)):
        code = hashlib.sha256(run.as_posix().encode()).hexdigest()[:4]
        names[code] = run.as_posix()
        project = run.name.split("-")[0]
        for step, message in sorted(closing_messages(run).items()):
            rows += [{"project": project, "step": step, "run": code, "text": text} for text in open_points(message)]
    rows.sort(key=lambda row: (row["project"], row["step"], row["run"]))
    return [{"id": number, **row} for number, row in enumerate(rows, 1)], names


if __name__ == "__main__":
    lines, runs = collect(sys.argv[2:])
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "lines.jsonl").open("w", encoding="utf-8") as out:
        out.writelines(json.dumps(line, ensure_ascii=False) + "\n" for line in lines)
    (folder / "runs.json").write_text(json.dumps(runs, indent=1) + "\n", encoding="utf-8")
    print(len(runs), "runs,", len(lines), "lines")
