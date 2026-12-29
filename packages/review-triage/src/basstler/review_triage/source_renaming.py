"""
A Python file's text with a pull request's renames applied where the triage applies
them: identifiers, imported module paths, documentation strings and comments, never
other string literals.
"""

from __future__ import annotations

import ast
import io
import tokenize
from dataclasses import dataclass
from functools import cached_property

from basstler.review_triage.python_source import PythonSource, SpecialImportName
from basstler.review_triage.renames import DOTTED_NAME_SEPARATOR, RenameMap
from basstler.review_triage.source_positions import SourcePositions, TextEdit

# %% the renamed text


@dataclass(frozen=True, kw_only=True)
class SourceRenaming:
    """
    One version of a Python file renamed by a pull request's renames, everything else
    kept as written.
    """

    source: PythonSource
    """
    The file's version, valid Python.
    """

    renames: RenameMap
    """
    The renames to apply.
    """

    @cached_property
    def positions(self) -> SourcePositions:
        """
        The positions of the file's nodes and tokens in its text.
        """
        return SourcePositions(text=self.source.text)

    @cached_property
    def tokens(self) -> tuple[tokenize.TokenInfo, ...]:
        """
        The file's tokens, in order.
        """
        return tuple(tokenize.generate_tokens(io.StringIO(self.source.text).readline))

    @cached_property
    def documentation_offsets(self) -> frozenset[int]:
        """
        The offset in the text each documentation string of the file starts at.
        """
        return frozenset(
            self.positions.node_offset(
                line=node.value.lineno, byte_column=node.value.col_offset
            )
            for node in ast.walk(self.source.tree)
            if isinstance(node, ast.stmt)
            and PythonSource.is_documentation(statement=node)
        )

    @cached_property
    def import_lines(self) -> frozenset[int]:
        """
        The lines of the file's import statements, other than those of ``__future__``.
        """
        return frozenset(
            line
            for node in ast.walk(self.source.tree)
            if isinstance(node, ast.Import)
            or (
                isinstance(node, ast.ImportFrom)
                and node.module != SpecialImportName.FUTURE_MODULE
            )
            for line in range(node.lineno, (node.end_lineno or node.lineno) + 1)
        )

    def renamed_text(self) -> str:
        """
        :return: The file's text with every identifier, imported module path,
            documentation string and comment the renames rename replaced.
        """
        return self.positions.edited(edits=self.edits())

    def edits(self) -> tuple[TextEdit, ...]:
        """
        :return: What the renames replace, in the order it occurs in the file.
        """
        edits: list[TextEdit] = []
        index = 0
        while index < len(self.tokens):
            end = self.name_end(index=index)
            run = self.tokens[index:end]
            text = "".join(token.string for token in run)
            renamed = self.renamed_run(run=run)
            if renamed != text:
                edits.append(
                    TextEdit(
                        start=self.positions.token_offset(position=run[0].start),
                        end=self.positions.token_offset(position=run[-1].end),
                        replacement=renamed,
                    )
                )
            index = end
        return tuple(edits)

    def renamed_run(self, *, run: tuple[tokenize.TokenInfo, ...]) -> str:
        """
        :param run: One token, or the tokens of one dotted path of an import.
        :return: Its text once renamed.
        """
        first = run[0]
        text = "".join(token.string for token in run)
        if PythonSource.is_identifier(token=first):
            return self.renames.renamed_identifier(identifier=text)
        if first.type == tokenize.COMMENT or (
            first.type == tokenize.STRING
            and self.positions.token_offset(position=first.start)
            in self.documentation_offsets
        ):
            return self.renames.renamed_prose(text=text)
        return text

    def name_end(self, *, index: int) -> int:
        """
        :param index: The index of a token in :attr:`tokens`.
        :return: The index right after it, or after the dotted path it starts when it
            is a name in an import.
        """
        end = index + 1
        first = self.tokens[index]
        if first.start[0] not in self.import_lines or not PythonSource.is_identifier(
            token=first
        ):
            return end
        while (
            self.tokens[end].string == DOTTED_NAME_SEPARATOR
            and self.tokens[end + 1].type == tokenize.NAME
        ):
            end += 2
        return end
