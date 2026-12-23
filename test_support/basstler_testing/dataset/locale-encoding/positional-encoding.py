from pathlib import Path

path = Path("notes.txt")

path.read_text("utf-8")
path.write_text("ä", "utf-8")
open(path, "r", -1, "utf-8")
path.open("r", -1, "utf-8")
