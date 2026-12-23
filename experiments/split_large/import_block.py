"""
The import statements a module needs while only some of its definitions are there.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, replace

# %% one statement


@dataclass(frozen=True, kw_only=True)
class ImportStatement:
    """
    One import statement of a module.
    """

    module: str | None
    """
    The module names are imported from, ``None`` for a plain ``import``.
    """

    aliases: tuple[str, ...]
    """
    What it imports, each as written, with its ``as`` name.
    """

    text: str
    """
    The statement as written.
    """

    group: int
    """
    How many times blank lines part the statements above it.
    """

    @staticmethod
    def bound_name(*, alias: str) -> str:
        """
        :param alias: Something imported, as written.
        :return: The name it binds.
        """
        original, _, chosen = alias.partition(" as ")
        return chosen or original.split(".")[0]

    def keeping(self, *, aliases: tuple[str, ...]) -> ImportStatement:
        """
        :param aliases: What to import.
        :return: The statement importing only that, as written when nothing changes.
        """
        if aliases == self.aliases:
            return self
        listed = ", ".join(aliases)
        text = (
            f"import {listed}"
            if self.module is None
            else f"from {self.module} import {listed}"
        )
        return replace(self, aliases=aliases, text=text)


# %% a module's imports


@dataclass(frozen=True, kw_only=True)
class ImportBlock:
    """
    The import statements at the top of one version of a module.
    """

    statements: tuple[ImportStatement, ...]
    """
    The statements, in order.
    """

    @classmethod
    def from_text(cls, *, text: str) -> ImportBlock:
        """
        :param text: The source of import statements.
        :return: The statements it holds.
        """
        lines = text.strip().splitlines()
        return cls(
            statements=tuple(
                ImportStatement(
                    module="." * node.level + (node.module or "")
                    if isinstance(node, ast.ImportFrom)
                    else None,
                    aliases=tuple(
                        f"{alias.name} as {alias.asname}"
                        if alias.asname
                        else alias.name
                        for alias in node.names
                    ),
                    text=ast.get_source_segment(text.strip(), node),
                    group=lines[: node.lineno].count(""),
                )
                for node in ast.parse(text.strip()).body
                if isinstance(node, ast.Import | ast.ImportFrom)
            )
        )

    @property
    def aliases(self) -> dict[tuple[str | None, str], str]:
        """
        The name each thing imported binds, by its module and how it is written.
        """
        return {
            (statement.module, alias): ImportStatement.bound_name(alias=alias)
            for statement in self.statements
            for alias in statement.aliases
        }

    @staticmethod
    def used_names(*, text: str) -> frozenset[str]:
        """
        :param text: A module without its imports.
        :return: Every name its code refers to and does not define itself.
        """
        module = ast.parse(text)
        defined = {
            statement.name
            for statement in module.body
            if isinstance(
                statement, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
            )
        }
        return frozenset(
            node.id for node in ast.walk(module) if isinstance(node, ast.Name)
        ).difference(defined)

    def serving(
        self, *, head: ImportBlock, body: str, always_kept: frozenset[str]
    ) -> ImportBlock:
        """
        :param head: The imports of the module's final version.
        :param body: The module's code as it stands, without imports.
        :param always_kept: Names imported though no code refers to them.
        :return: These imports, less those the code no longer needs, and with each of
            the final version's it needs besides, near where that version has it.
        """
        used = self.used_names(text=body) | always_kept
        final = head.aliases
        rebound = {bound for bound in final.values()}
        kept: list[ImportStatement] = []
        for statement in self.statements:
            aliases = tuple(
                alias
                for alias in statement.aliases
                if statement.module == "__future__"
                or (
                    (bound := ImportStatement.bound_name(alias=alias)) in used
                    and ((statement.module, alias) in final or bound not in rebound)
                )
            )
            if aliases:
                kept.append(statement.keeping(aliases=aliases))
        present = set(ImportBlock(statements=tuple(kept)).aliases)
        position = 0
        for statement in head.statements:
            needed = tuple(
                alias
                for alias in statement.aliases
                if statement.module == "__future__"
                or ImportStatement.bound_name(alias=alias) in used
            )
            missing = [
                alias for alias in needed if (statement.module, alias) not in present
            ]
            holder = next(
                (
                    index
                    for index, each in enumerate(kept)
                    if each.module == statement.module
                    and (each.module is not None or each.aliases == needed)
                ),
                None,
            )
            if missing and holder is None:
                kept.insert(position, statement.keeping(aliases=needed))
                present |= {(statement.module, alias) for alias in needed}
                holder = position
            elif missing:
                aliases = tuple(sorted({*kept[holder].aliases, *missing}))
                kept[holder] = (
                    statement
                    if set(aliases) == set(statement.aliases)
                    else kept[holder].keeping(aliases=aliases)
                )
                present |= {(statement.module, alias) for alias in missing}
            if holder is not None:
                position = holder + 1
        return ImportBlock(statements=tuple(kept))

    @property
    def text(self) -> str:
        """
        The statements' source, a blank line between two groups.
        """
        above = [None, *self.statements]
        return "\n".join(
            f"\n{statement.text}"
            if before is not None and before.group != statement.group
            else statement.text
            for before, statement in zip(above, self.statements, strict=False)
        )
