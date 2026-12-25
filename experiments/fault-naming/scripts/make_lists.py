"""Write the list each effects reader gets, in the form of ../free-look/effects/reader_list.py, with a number before each line to answer.

usage: FACTS=... make_lists.py OUT_FOLDER KEY... (an empty file: nothing new that the program can tell)
"""

import pathlib
import subprocess
import sys

here = pathlib.Path(__file__).parent.resolve()
out, *keys = sys.argv[1:]
pathlib.Path(out).mkdir(parents=True, exist_ok=True)
for key in keys:
    shown = subprocess.run([sys.executable, "reader_list.py", key], cwd=here.parent / "free-look/effects", capture_output=True, encoding="utf-8", check=True).stdout.splitlines()
    lines, number = [], 0
    for line in shown[1:-1]:
        if line.startswith("  "):
            number += 1
            line = f"  {number}. {line.strip()}"
        lines.append(line)
    pathlib.Path(out, f"{key}.md").write_text("\n".join(lines) + "\n" if number else "", encoding="utf-8")
    print(key, number, "lines", sum(len(x.split()) for x in lines), "words")
