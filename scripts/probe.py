from pathlib import Path

script = Path("plugin/hooks/resolve-personal-notes-config.sh")
text = script.read_text(encoding="utf-8")
old = 'REPOSITORY_ANSWER="$(git -C "${PROJECT_ROOT}" rev-parse'
assert text.count(old) == 1
new = 'REPOSITORY_ANSWER="$(cd "${PROJECT_ROOT}" && git rev-parse'
script.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
