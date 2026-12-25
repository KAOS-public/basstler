"""
Show on the code of main that mistakes named in drawn sentences are still there. A test
passes while its mistake is there, on the source of main at ``d7421c455``.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml

from basstler.code_rules import tree_removal
from basstler.code_rules.bash_by_name import BashRun
from basstler.code_rules.posix_path_text import PosixPathTextChecker
from basstler.code_rules.tree_removal import DirectoryTreeRemovalChecker
from basstler.git.commands import GitCommandRunner
from basstler.git.commands import GitCommandFailed
from basstler.personal_notes.branch import ScratchWorktree
from basstler.personal_notes.git_identity import CommitAuthor
from basstler.plan.handover import PlanHandover
from basstler.plan.model import PlanManifest
from basstler.text_file import TextFile
from basstler.upstream_reviews.failure_logs import FailureLog
from basstler.upstream_reviews.report import UpstreamPullRequestReport

NAME = "Sam Davis Jr."
"""A made-up name that ends in a dot."""


@pytest.fixture
def git(tmp_path: Path) -> GitCommandRunner:
    """:return: A repository without a commit, whose author has the made-up name."""
    for command in (("init", "-q"), ("config", "user.name", NAME)):
        subprocess.run(("git", "-C", tmp_path, *command), check=True)
    mailbox = ("config", "user.email", "sam@example.com")
    subprocess.run(("git", "-C", tmp_path, *mailbox), check=True)
    return GitCommandRunner(working_directory=tmp_path)


def test_skill_head_is_no_yaml() -> None:
    """The description holds a colon and a space without quotes."""
    main = Path(tree_removal.__file__).parents[5]
    skill = main / "plugin/skills/stacked-pr-maintenance/SKILL.md"
    with pytest.raises(yaml.YAMLError):
        yaml.safe_load(TextFile(path=skill).read().split("---")[1])


def test_bash_named_after_another_argument_is_missed() -> None:
    """The same call is found when the command line comes first."""
    start = "import subprocess; subprocess.run"
    assert BashRun.sources_in(source=f"{start}(['bash', 'x'], cwd=a)")
    assert not BashRun.sources_in(source=f"{start}(cwd=a, args=['bash', 'x'])")


def test_removal_gets_a_false_reason(tmp_path: Path) -> None:
    """The call passes the directory and ``ignore_errors``, and nothing more."""
    path = tmp_path / "part.py"
    TextFile(path=path).write(text="import shutil\nshutil.rmtree(a, True)\n")
    [violation] = DirectoryTreeRemovalChecker().violations(path=path)
    assert "it passes more than the directory" in violation.description


def test_text_of_a_joined_path_is_missed(tmp_path: Path) -> None:
    """Of two paths turned into text, only the one on line 2 is found."""
    path = tmp_path / "part.py"
    lines = ('str(Path("a").with_name("b"))', 'str(Path("a").joinpath("b"))')
    TextFile(path=path).write(text="\n".join(("from pathlib import Path", *lines, "")))
    found = PosixPathTextChecker().violations(path=path)
    assert [it.first_line for it in found] == [2]


def test_items_with_an_empty_id_are_one() -> None:
    """The second item is marked done though only the first has landed."""
    items = [{"id": None, "branch": it, "status": "open"} for it in ("one", "two")]
    manifest = PlanManifest(content={"id": "plan", "items": items})
    marked = manifest.mark_items_done(identifiers={manifest.items[0].identifier})
    assert [it["status"] for it in marked.content["items"]] == ["done", "done"]


def test_handover_beside_a_file_that_is_no_text(tmp_path: Path) -> None:
    """A stray file nobody needs stops the reading."""
    (tmp_path / ".DS_Store").write_bytes(b"\x00\xff\xfe\x80")
    with pytest.raises(UnicodeDecodeError):
        PlanHandover.from_directory(directory=tmp_path)


def test_fence_in_a_log_closes_the_quote() -> None:
    """Between the two fences of the report stands a third of the same length."""
    log = FailureLog(check_name="test", lines=["before", "```", "after"])
    report = UpstreamPullRequestReport(snapshot=None, failure_logs=[log])
    lines = report._render_failure_logs()
    assert [it for it in lines if it.startswith("```")] == ["```"] * 3


def test_name_with_a_dot_matches(git: GitCommandRunner) -> None:
    """One sentence that the reader confirmed is wrong here: git 2.43.0 keeps the dot."""
    recorded = CommitAuthor.from_configuration(
        git=git, configuration=f"[user]\nname = {NAME}\nemail = sam@example.com\n"
    )
    assert recorded == CommitAuthor.in_force(git=git)


def test_failed_worktree_leaves_its_folder(git: GitCommandRunner) -> None:
    """Nobody removes the folder, since the block is never entered."""
    worktree = ScratchWorktree(git=git, commit="missing")
    with pytest.raises(GitCommandFailed), worktree:
        pass
    assert worktree.directory.exists()
    worktree.directory.rmdir()
