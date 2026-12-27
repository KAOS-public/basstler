"""
Posts through GitHub's command line written as one string, and with options between the
words of its subcommand.
"""

from __future__ import annotations

import shlex
import subprocess

number = 7
repository = "owner/name"
subprocess.run("gh issue comment 7 --body done", shell=True)  # violation
subprocess.run(shlex.split(f"gh pr comment {number}"))  # violation
subprocess.run(f"gh --repo {repository} pr review 7", shell=True)  # violation
command = (
    "gh issue "  # violation
    "create --title done"
)
subprocess.run(
    "gh issue "  # violation
    f"comment {number}",
    shell=True,
)
subprocess.run(["gh", "issue", "--repo", repository, "comment", "7"])  # violation
subprocess.run(["gh", "pr", "--repo=owner/name", "review", "7"])  # violation

subprocess.run("gh issue view 7 --comments", shell=True)
subprocess.run(["gh", "issue", "list", "--search", "comment"])
message = "never post with gh issue comment"
rule = "gh issue comment is what we never use"
options = ("issue", "-x", "comment")
