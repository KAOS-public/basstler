"""
Finds command lines that post an issue, a comment or a review through GitHub's command
line, instead of sending a write built from a :class:`basstler.github.post.GitHubPost`.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise
from pathlib import Path
from typing import override

import libcst
from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.syntax import ExpressionSyntax
from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.syntax_tree_checker import SyntaxTreeChecker

COMMAND_LINE = "gh"
"""
The name GitHub's command line is started by.
"""

# %% the subcommands that post


class GitHubCommandLinePost(StrEnum):
    """
    The subcommands of GitHub's command line that post a body on GitHub.
    """

    ISSUE_COMMENT = "issue comment"
    """
    Comments on an issue or a pull request.
    """

    ISSUE_CREATION = "issue create"
    """
    Opens an issue.
    """

    PULL_REQUEST_COMMENT = "pr comment"
    """
    Comments on a pull request.
    """

    PULL_REQUEST_REVIEW = "pr review"
    """
    Reviews a pull request, with a body of its own.
    """

    @property
    def words(self) -> tuple[str, ...]:
        """
        The subcommand's words, as a command line lists them.
        """
        return tuple(self.split())


# %% the pattern


class CommandLineSequence(CodePattern):
    """
    A list or a tuple, the shapes a command line is written in.

        >>> CommandLineSequence.sources_in(source="run(['gh', 'issue'], {1, 2})")
        ["['gh', 'issue']"]
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        return matchers.OneOf(matchers.List(), matchers.Tuple())


class WrittenOutString(CodePattern):
    """
    A string or an f-string, whole where it is written in several parts.

        >>> WrittenOutString.sources_in(source="run('gh issue', f'gh {name}', b'gh', path)")
        ["'gh issue'", "f'gh {name}'", "b'gh'"]
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        return matchers.OneOf(
            matchers.SimpleString(),
            matchers.FormattedString(),
            matchers.ConcatenatedString(),
        )


class CommandLineExpression(CodePattern):
    """
    An expression a command line can be written as: a list, a tuple or a string.

        >>> CommandLineExpression.sources_in(source="run([name]); run('gh issue'); run(name)")
        ['[name]', "'gh issue'"]
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        return matchers.OneOf(CommandLineSequence.matcher, WrittenOutString.matcher)


# %% the words of a command line


@dataclass(frozen=True, kw_only=True)
class CommandLineWords:
    """
    The words of a command line, as far as the code writes them out.
    """

    words: tuple[str | None, ...]
    """
    Each word, ``None`` for one the code computes.
    """

    @classmethod
    def of_sequence(cls, *, sequence: libcst.List | libcst.Tuple) -> CommandLineWords:
        """
        :param sequence: A command line written as a list or a tuple.
        :return: The literal text of each of its elements.
        """
        return cls(
            words=tuple(
                ExpressionSyntax(expression=element.value).literal_text
                for element in sequence.elements
            )
        )

    @classmethod
    def of_text(cls, *, string: libcst.BaseString) -> CommandLineWords:
        """
        :param string: A command line written as one string.
        :return: The words between its spaces, those holding a value put into an
            f-string left as the code writes them.
        """
        return cls(words=tuple(cls.written_text(string=string).split()))

    @classmethod
    def written_text(cls, *, string: libcst.BaseString) -> str:
        """
        :param string: A string of a module.
        :return: Its text, with each field of an f-string as one pair of braces; empty
            for bytes.
        """
        if isinstance(string, libcst.ConcatenatedString):
            return cls.written_text(string=string.left) + cls.written_text(
                string=string.right
            )
        if isinstance(string, libcst.FormattedString):
            return "".join(
                part.value if isinstance(part, libcst.FormattedStringText) else "{}"
                for part in string.parts
            )
        return ExpressionSyntax(expression=string).literal_text or ""

    def begin_with(self, *, command: tuple[str, ...]) -> bool:
        """
        :param command: The words of a command.
        :return: Whether the command line starts with them, in their order and with
            nothing but options and their values between them.

        >>> def begins(line: str) -> bool:
        ...     return CommandLineWords(words=tuple(line.split())).begin_with(
        ...         command=("issue", "comment")
        ...     )
        >>> [begins(line) for line in ("issue comment 7", "issue --repo o/r comment")]
        [True, True]
        >>> [begins(line) for line in ("issue list comment", "an issue comment")]
        [False, False]
        """
        first, *others = command
        if self.words[:1] != (first,):
            return False
        return not others or any(
            CommandLineWords(words=self.words[start:]).begin_with(command=tuple(others))
            for start in range(1, len(self.words))
            if self.are_options(words=self.words[1:start])
        )

    def hold(self, *, command: tuple[str, ...]) -> bool:
        """
        :param command: The words of a command.
        :return: Whether the command line, from one of its words on, begins with them.
        """
        return any(
            CommandLineWords(words=self.words[start:]).begin_with(command=command)
            for start in range(len(self.words))
        )

    @staticmethod
    def are_options(*, words: tuple[str | None, ...]) -> bool:
        """
        :param words: Consecutive words of a command line.
        :return: Whether each is an option, or stands right after one as its value.
        """
        is_option = [word is not None and word.startswith("-") for word in words]
        return all(
            option or preceding_option
            for preceding_option, option in pairwise([False, *is_option])
        )


# %% the check


@dataclass(frozen=True, kw_only=True)
class GitHubCommandLinePostChecker(SyntaxTreeChecker):
    """
    Finds lists and tuples holding the words of a :class:`GitHubCommandLinePost`
    subcommand, and strings that are such a command line.
    """

    @classproperty
    @override
    def required_texts(cls) -> tuple[str, ...]:
        """
        :attr:`CodeRuleChecker.required_texts`: the last word of each subcommand.
        """
        return tuple(post.words[-1] for post in GitHubCommandLinePost)

    @override
    def violations_of_module(
        self, *, path: Path, module: PositionedModule
    ) -> Iterator[CodeRuleViolation]:
        expressions = CommandLineExpression.nodes_in(module=module)
        parts = {
            part
            for node in expressions
            if isinstance(node, libcst.ConcatenatedString)
            for part in (node.left, node.right)
        }
        for node in expressions:
            if node in parts:
                continue
            for post in GitHubCommandLinePost:
                if not self.runs(expression=node, post=post):
                    continue
                location = module.positions[node]
                yield CodeRuleViolation(
                    path=path,
                    first_line=location.start.line,
                    last_line=location.end.line,
                    description=f"posts through `{COMMAND_LINE} {post}`; send a NewIssue or "
                    "IssueComment built from a GitHubPost (basstler.github.post) instead",
                )

    @staticmethod
    def runs(*, expression: libcst.CSTNode, post: GitHubCommandLinePost) -> bool:
        """
        :param expression: A sequence or a string.
        :param post: A subcommand that posts.
        :return: Whether *expression* is a command line running *post*; only a string
            has to name the executable too, as prose may hold the same words.
        """
        if isinstance(expression, libcst.List | libcst.Tuple):
            return CommandLineWords.of_sequence(sequence=expression).hold(
                command=post.words
            )
        return CommandLineWords.of_text(
            string=libcst.ensure_type(expression, libcst.BaseString)
        ).begin_with(command=(COMMAND_LINE, *post.words))
