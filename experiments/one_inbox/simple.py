"""
Writes mockups/simple.html from the sample boards: every open row in one list, no
ranking.

Run: .venv/bin/python experiments/one_inbox/simple.py Open it with #notes behind its
address to see each row's note too.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

from basstler.orchestration.inbox.board_reading import BoardExport
from basstler.orchestration.inbox.board_rows import BoardItem, ItemKind
from basstler.orchestration.inbox.row_reading import BoardRow
from basstler.orchestration.inbox.web_page import WebPage
from basstler.text_file import TextFile

HERE = Path(__file__).parent
SAMPLE = HERE.parents[1] / "test_support/basstler_testing/dataset/orchestrator-boards"
STYLE = """
:root{color-scheme:light dark;--bg:light-dark(#fff,#16191d);--ink:light-dark(#1b1f24,#eceff2);--soft:light-dark(#59616b,#a4adb8);--rule:light-dark(#dde1e6,#30363d)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:18px/1.45 system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:720px;margin:auto;padding:20px 18px 60px}h1,h2{font-size:22px;margin:26px 0 8px}ul{list-style:none;margin:0;padding:0}
li{padding:13px 0;border-top:1px solid var(--rule)}a{color:inherit;font-weight:600;text-decoration-color:var(--soft);text-underline-offset:3px}
span,.note,footer{color:var(--soft);font-size:16px}.note{display:none;margin:4px 0 0}main:target .note{display:block}footer{margin-top:30px}
"""


def section(*, rows: list[BoardRow[BoardItem]], heading: str, name: str) -> str:
    """
    One list; rows about one page are one line naming each board.
    """
    pages: dict[str, list[BoardRow[BoardItem]]] = {}
    for row in rows:
        pages.setdefault(WebPage(url=row.content.url).address, []).append(row)
    lines = []
    for same in pages.values():
        content = same[0].content
        boards = " and ".join(row.board.title for row in same)
        number = WebPage(url=content.url).number
        lines.append(
            f'<li><a href="{escape(content.url)}">{escape(content.title)} {number}</a> <span>{escape(boards)}</span>'
            f'<p class="note">{escape(content.note or "")}</p></li>'
        )
    return f'<section id="{name}"><h2>{len(lines)} {heading}</h2><ul>{"".join(lines)}</ul></section>'


rows = [row for board in BoardExport(folders=(SAMPLE,)).boards() for row in board.items]
asked = [row for row in rows if row.content.kind.needs_the_person]
held = [row for row in rows if row.content.kind is ItemKind.HOLD]
TextFile(path=HERE / "mockups/simple.html").write(
    text=f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Open rows</title><meta name="viewport" content="width=device-width,initial-scale=1"><style>{STYLE}</style></head>
<body><main id="notes">{section(rows=asked, heading="need you", name="asked")}{section(rows=held, heading="on hold", name="held")}
<footer>Sample data from basstler’s public pull requests; some wording is invented.</footer></main></body></html>
"""
)
