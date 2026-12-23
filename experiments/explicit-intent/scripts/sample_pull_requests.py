"""Draw merged pull requests that add functions, and unpack each one's parent commit.

usage: sample_pull_requests.py WORK OUT.json PER_PROJECT SEED NAME=REPO:PREFIX[:SINCE] ...
"""

import json
import pathlib
import random
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from code_reading import functions, git, python_sources


def main():
    work, out, count, seed, *projects = sys.argv[1:]
    picked, totals = [], {}
    for project in projects:
        name, rest = project.split("=")
        repo, prefix, since = rest.split(":")
        head = "origin/main" if name == "basstler" else "HEAD"
        merged = [
            line.split("\t")
            for line in git(
                repo, "log", "--first-parent", f"--since={since}", "--format=%H%x09%s", head
            ).splitlines()
            if re.search(r"#\d+", line)
        ]
        random.Random(f"{seed}{name}").shuffle(merged)
        looked, kept = 0, 0
        for commit, title in merged:
            if kept == int(count):
                break
            looked += 1
            changed = [
                p
                for p in git(repo, "diff", "--name-only", f"{commit}^1", commit, "--", prefix).splitlines()
                if p.endswith(".py")
            ]
            if not changed or len(changed) > 60:
                continue
            before = functions(python_sources(repo, f"{commit}^1", changed))
            after = functions(python_sources(repo, commit, changed))
            old_names = {n.split(".")[-1] for _, n in before}
            added = [
                {"function": f"{p}::{n}", "source": "\n".join(t.splitlines()[d.lineno - 1 : d.end_lineno])}
                for (p, n), (d, t) in after.items()
                if n.split(".")[-1] not in old_names
                and not n.split(".")[-1].startswith("__")
                and d.end_lineno - d.lineno >= 4
            ]
            if not added:
                continue
            kept += 1
            key = f"{name}-{re.findall(r'#(\d+)', title)[-1]}"
            folder = pathlib.Path(work, key)
            folder.mkdir(parents=True, exist_ok=True)
            archive = subprocess.run(["git", "-C", repo, "archive", f"{commit}^1", "--", prefix.split("/")[0]], capture_output=True, check=True).stdout
            subprocess.run(["tar", "x", "-C", folder], input=archive, check=True)
            picked.append({"key": key, "project": name, "commit": commit, "title": title, "added": added})
        totals[name] = {"merged since": since, "merged pull requests": len(merged), "looked at": looked, "adding functions": kept}
    json.dump({"totals": totals, "pull_requests": picked}, open(out, "w"), indent=1)
    print(json.dumps(totals, indent=1))


main()
