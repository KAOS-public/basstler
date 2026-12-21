"""
Tests for :mod:`basstler.shell_command`: the commands a shell command line runs, told
from the text it only mentions.
"""

from __future__ import annotations

import pytest

from basstler.shell_command import ShellCommand, ShellScript

# %% the commands a line runs


@pytest.mark.parametrize(
    ("script", "commands"),
    [
        ("git status", [("git", "status")]),
        (
            "cd x && git add . ; ls | wc",
            [("cd", "x"), ("git", "add", "."), ("ls",), ("wc",)],
        ),
        ("git add .\ngit status", [("git", "add", "."), ("git", "status")]),
        ("git add \\\n  file", [("git", "add", "file")]),
        (
            "git commit -m 'a; b' -m \"c && d\"",
            [("git", "commit", "-m", "a; b", "-m", "c && d")],
        ),
        ("echo 'it'\"'\"'s' a\\ b", [("echo", "it's", "a b")]),
        ("echo ''", [("echo", "")]),
        ("ls # git push --force", [("ls",)]),
        ("echo a#b", [("echo", "a#b")]),
        ("ls > git 2>&1 &>log -l", [("ls", "-l")]),
        ("cat <<< word", [("cat",)]),
        ("(git push) & ls", [("git", "push"), ("ls",)]),
        ("if git diff; then git push; fi", [("git", "diff"), ("git", "push")]),
        ("A=1 B='2 3' git push", [("git", "push")]),
        ("", []),
    ],
)
def test_each_command_of_a_line_is_read_as_its_words(
    script: str, commands: list[tuple[str, ...]]
):
    """
    Each line beside the words of the commands it runs, quotes and redirections removed.
    """
    assert [command.words for command in ShellScript(script).commands] == commands


@pytest.mark.parametrize(
    ("script", "commands"),
    [
        ('echo "$(git push)"', [("git", "push"), ("echo", "$(git push)")]),
        ("echo `git push`", [("git", "push"), ("echo", "`git push`")]),
        ("diff <(git show) x", [("git", "show"), ("diff", "<(git show)", "x")]),
        ("echo '$(git push)'", [("echo", "$(git push)")]),
        ('echo "\\$(git push)"', [("echo", "$(git push)")]),
        ('echo "${name:-x y}"', [("echo", "${name:-x y}")]),
    ],
)
def test_a_substituted_command_is_read_before_the_command_it_is_in(
    script: str, commands: list[tuple[str, ...]]
):
    """
    Each line beside the commands it runs: a substitution runs, also within double
    quotes, and quoted text does not.
    """
    assert [command.words for command in ShellScript(script).commands] == commands


@pytest.mark.parametrize(
    "script",
    [
        "cat <<'EOF'\ngit push --force\nit's \"open\nEOF\nls",
        "cat <<-EOF\n\tgit push --force\n\tEOF\nls",
        'cat <<"EOF" | tee log\ngit push --force\nEOF\nls',
    ],
)
def test_a_here_document_is_no_command(script: str):
    """
    The text handed to a command is skipped, and the command after it is read.
    """
    programs = {command.words[0] for command in ShellScript(script).commands}
    assert programs <= {"cat", "tee", "ls"}
    assert "ls" in programs


def test_a_message_built_from_a_here_document_is_one_word():
    """
    The way sessions write a long commit message leaves its text out of the commands,
    whatever quotes it holds.
    """
    script = (
        "git commit -m \"$(cat <<'EOF'\n"
        'Don\'t use "git commit --no-verify"\n'
        "git push --force\n"
        'EOF\n)" && ls'
    )
    commands = [command.words for command in ShellScript(script).commands]
    assert [words[:3] for words in commands] == [
        ("cat",),
        ("git", "commit", "-m"),
        ("ls",),
    ]


@pytest.mark.parametrize(
    "script", ["echo 'open", 'echo "open', "echo $(ls", "echo `ls"]
)
def test_an_unfinished_line_is_read_as_far_as_it_goes(script: str):
    """
    A line the shell itself refuses raises nothing here.
    """
    assert "echo" in [command.words[0] for command in ShellScript(script).commands]


# %% the program a command runs


@pytest.mark.parametrize(
    ("script", "arguments"),
    [
        ("git push", [("push",)]),
        ("/usr/bin/git push", [("push",)]),
        ("timeout 60 git push", [("push",)]),
        ("sudo -u me env A=1 git push", [("push",)]),
        ("bash -lc 'cd x && git push'", [("push",)]),
        ("eval 'git push'", [("push",)]),
        ("echo git push", []),
        ("grep -r 'git push' .", []),
        ("bash script.sh git push", []),
    ],
)
def test_the_calls_of_a_program_are_found_through_what_runs_it(
    script: str, arguments: list[tuple[str, ...]]
):
    """
    Each line beside the arguments of the git calls it makes, a line only naming git
    making none.
    """
    calls = ShellScript(script).calls_of("git")
    assert calls == [ShellCommand(("git", *words)) for words in arguments]
