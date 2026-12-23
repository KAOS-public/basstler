"""
Definitions and statements that stand elsewhere, extracted and inlined functions, and
removed definitions.
"""

from __future__ import annotations

import ast
import builtins
from abc import abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.class_property import classproperty
from basstler.code_catalogue.python_source import ParsedSource
from basstler.review_triage.name_scopes import NameScope

from semantic_diff.action import (
    Action,
    ActionInPlaces,
    Effect,
    Family,
    Judgement,
    Recognition,
    Transition,
    counted,
    grouped,
    listed,
    quoted,
)
from semantic_diff.alignment import IMPORT_NODES, AlignedBlock
from semantic_diff.code_base import BlockPlace, CodeBase, DefinitionPlace
from semantic_diff.definitions import MODULE_ADDRESS, Definition
from semantic_diff.source_file import (
    DEFINITION_NODES,
    FUNCTION_NODES,
    CharacterEdit,
    code_of,
    code_tokens,
)

# %% places of the head in the state


@dataclass(frozen=True)
class HeadPlaces:
    """
    Finds where in the state something of the head would stand.
    """

    recognition: Recognition
    """
    The state beside the head.
    """

    @cached_property
    def block_by_statement(self) -> dict[int, tuple[AlignedBlock, int]]:
        """
        The block of each statement of the head in a matched definition, with its index
        in it, by the identity of its node.
        """
        return {
            id(statement): (block, index)
            for block in self.recognition.aligned.blocks
            for index, statement in enumerate(block.after)
        }

    def place_of(
        self, file: BlockPlace | DefinitionPlace, node: ast.stmt
    ) -> BlockPlace | None:
        """
        :param file: A place in the head's file holding the statement.
        :param node: A statement of the head.
        :return: Where it would stand in the state, ``None`` when what holds it is not
            there yet.
        """
        if file.file not in self.recognition.state.files:
            is_top_level = node in self.recognition.head.files[file.file].tree.body
            return (
                BlockPlace(file.file, MODULE_ADDRESS, ("body",), 0)
                if (is_top_level)
                else None
            )
        found = self.block_by_statement.get(id(node))
        return found[0].insertion_place(found[1]) if found else None


# %% definitions


class MoveDefinition(Action):
    """
    A function or class at another place, its text unchanged.
    """

    source: DefinitionPlace
    """
    What is moved.
    """

    target: BlockPlace
    """
    Where it goes, counted before it is moved; its file is created when missing.
    """

    @classproperty
    def order(cls) -> int:
        return 30

    @classproperty
    def family(cls) -> Family:
        """
        Code goes elsewhere or is called otherwise.
        """
        return Family.REORGANISING

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        places = HeadPlaces(recognition)
        paired = {
            (id(block.before[first]), id(block.after[second]))
            for block in recognition.aligned.blocks
            for first, second in block.pairs
        }
        after_by_before = recognition.matcher.after_by_before
        for pair in recognition.matcher.pairs:
            before = recognition.state.definition(pair.before)
            after = recognition.head.definition(pair.after)
            owner = DefinitionPlace(pair.before.file, before.owner_address)
            new_owner = DefinitionPlace(pair.after.file, after.owner_address)
            stays = after_by_before.get(owner, owner) == new_owner
            if before.name != after.name or (
                stays and (id(before.node), id(after.node)) in paired
            ):
                continue
            if stays and id(after.node) not in places.block_by_statement:
                continue
            target = places.place_of(pair.after, after.node)
            if target is not None:
                yield cls(pair.before, target)

    def apply(self, code: CodeBase) -> CodeBase | None:
        definition = code.definition(self.source)
        if definition is None:
            return None
        indentation = code.indentation_in(self.target)
        if self.target.file not in code.files:
            indentation = 0
        if indentation is None:
            return None
        text = code.lines_of(
            self.source.file,
            [definition.node],
            indentation - definition.node.col_offset,
        )
        removal = code.removal_edits(
            self.source.file, definition.block, [definition.node]
        )
        if removal is None:
            return None
        if self.target.file not in code.files:
            created = code.with_definition(self.target, text)
            return created.edited({self.source.file: removal}) if created else None
        insertion = code.definition_insertion(self.target, text)
        if insertion is None:
            return None
        edits = {self.source.file: removal}
        edits[self.target.file] = (
            edits.get(self.target.file, []) + insertion[self.target.file]
        )
        return code.edited(edits)

    @property
    def is_within_owner(self) -> bool:
        """
        Whether it stays in the same file and class.
        """
        owner = self.source.address.rpartition(".")[0]
        return self.target.file == self.source.file and self.target.address == owner

    @property
    def sentence(self) -> str:
        name = quoted(self.source.address)
        if self.is_within_owner:
            return f"Move {name} to another place in {self.source.file.name}"
        target = self.target.holder
        into = f"{quoted(target.address)} in " if target.address else ""
        if self.target.file == self.source.file:
            return f"Move {name} into {into or 'the top level of '}{target.file.name}"
        return f"Move {name} from {self.source.file} to {into}{self.target.file}"

    def judge(self, transition: Transition) -> Judgement:
        definition = transition.before.definition(self.source)
        doubt = MovedNames(definition, self, transition).doubt()
        if doubt:
            return Judgement(Effect.UNKNOWN, doubt)
        return Judgement(
            Effect.KEEPS,
            "nobody outside the repository uses its old place, and nothing reads the "
            "order definitions are written in",
        )


@dataclass(frozen=True)
class MovedNames:
    """
    Whether the names a moved definition uses mean the same where it stands now.
    """

    definition: Definition
    """
    The definition before the move.
    """

    action: MoveDefinition
    """
    The move.
    """

    transition: Transition
    """
    The code around the move.
    """

    def doubt(self) -> str | None:
        """
        :return: What may make the move change behaviour, ``None`` when nothing found
            does.
        """
        node = self.definition.node
        before, after = self.transition.before, self.transition.head
        source, target = self.action.source.file, self.action.target.file
        if self.definition.owner is not None or self.action.target.address:
            if self.action.is_within_owner and not node.decorator_list:
                return (
                    self.repeated_name(self.definition.block)
                    or self.use_while_loading(self.definition.block)
                    or self.early_names(node)
                )
            return "its class or function changes"
        if node.decorator_list:
            return "a decorator runs at another moment"
        if isinstance(node, ast.ClassDef) and (node.keywords or node.bases):
            return "its base classes run code at another moment"
        if len(self.action.target.steps) != 1:
            return "it stands in a block that may not run"
        repeated = self.repeated_name(self.definition.block)
        if repeated:
            return repeated
        if source == target:
            return self.use_while_loading(self.definition.block) or self.early_names(
                node
            )
        state_table, head_table = before.definitions(source), after.definitions(target)
        if head_table is None:
            return "its new file cannot be read"
        old_scope = NameScope.opened_by(state_table.source.tree)
        new_scope = NameScope.opened_by(head_table.source.tree)
        if old_scope.imports_everything or new_scope.imports_everything:
            return "a wildcard import hides what its names mean"
        old_imports = state_table.source.parsed.import_bindings
        new_imports = head_table.source.parsed.import_bindings
        for name in sorted(self.names_used(node)):
            if name == node.name:
                continue
            if name.startswith("__"):
                return f"{quoted(name)} is not the same in the new file"
            is_builtin = name in dir(builtins)
            bound_old, bound_new = (
                name in old_scope.bindings,
                name in new_scope.bindings,
            )
            if not bound_old and not bound_new and is_builtin:
                continue
            sources = old_imports.sources_of(name), new_imports.sources_of(name)
            if len(sources[0]) != 1 or sources[0] != sources[1]:
                return f"{quoted(name)} may mean something else in the new file"
            if any(
                len(scope.bindings.get(name, ())) != 1
                for scope in (old_scope, new_scope)
            ):
                return f"{quoted(name)} is bound more than once"
        if self.transition.repository.takes_from_after(source, node.name):
            return "somebody may still look for it in its old file"
        return (
            self.use_while_loading(self.definition.block)
            or self.use_while_loading(head_table.source.tree.body)
            or self.early_names(node)
        )

    def use_while_loading(self, block: list[ast.stmt]) -> str | None:
        """
        :param block: Statements it stood or stands among.
        :return: A doubt when one of them uses it as soon as it is reached, not only when a
            function in it is called.
        """
        name = self.definition.name
        for statement in block:
            if isinstance(statement, DEFINITION_NODES) and statement.name == name:
                continue
            pending: list[ast.AST] = [statement]
            while pending:
                node = pending.pop()
                if isinstance(node, ast.Name) and node.id == name:
                    return "the code around it uses it while the file is loaded"
                kept = ast.iter_child_nodes(node)
                if isinstance(node, FUNCTION_NODES):
                    kept = (*node.decorator_list, node.args)
                pending.extend(kept)
        return None

    @staticmethod
    def early_names(node: ast.stmt) -> str | None:
        """
        :param node: A definition.
        :return: A doubt when code of it runs where it stands, such as a default.
        """
        if isinstance(node, ast.ClassDef):
            plain = (*FUNCTION_NODES, ast.Pass)
            if not all(
                isinstance(one, plain) or ParsedSource.is_documentation(one)
                for one in node.body
            ):
                return "code of its body runs at another moment"
            functions = [one for one in node.body if isinstance(one, FUNCTION_NODES)]
        else:
            functions = [node]
        for function in functions:
            defaults = (*function.args.defaults, *function.args.kw_defaults)
            if function.decorator_list or not all(
                one is None or isinstance(one, ast.Constant) for one in defaults
            ):
                return "a default or decorator is computed at another moment"
            annotated = [
                one.annotation
                for one in ast.walk(function.args)
                if isinstance(one, ast.arg)
            ]
            if any(one is not None for one in (*annotated, function.returns)):
                return "its annotations may be evaluated at another moment"
        return None

    @staticmethod
    def repeated_name(block: list[ast.stmt]) -> str | None:
        """
        :param block: The statements it stood among.
        :return: A doubt when one of its names is bound twice there, as the last one wins.
        """
        names = [
            name
            for statement in block
            for name in NameScope.opened_by(ast.Module([statement], [])).bindings
        ]
        return (
            "a name is bound twice there, and the last one wins"
            if len(names) != len(set(names))
            else None
        )

    @staticmethod
    def names_used(node: ast.stmt) -> set[str]:
        """
        :param node: A definition.
        :return: The names it writes; those it binds itself too, which only makes the
            check stricter.
        """
        bound = {one.arg for one in ast.walk(node) if isinstance(one, ast.arg)} | {
            one.id
            for one in ast.walk(node)
            if isinstance(one, ast.Name) and isinstance(one.ctx, ast.Store)
        }
        return {one.id for one in ast.walk(node) if isinstance(one, ast.Name)} - bound


class RemoveDefinitions(Action):
    """
    Functions or classes taken out of one place.
    """

    holder: DefinitionPlace
    """
    What holds them: a class, a function or the module.
    """

    addresses: tuple[str, ...]
    """
    Their addresses.
    """

    @classproperty
    def order(cls) -> int:
        return 90

    @classproperty
    def is_removal(cls) -> bool:
        """
        It only takes something out.
        """
        return True

    @classproperty
    def most_together(cls) -> int:
        """
        How many one sentence names at most.
        """
        return 3

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        matcher = recognition.matcher
        kept = set(matcher.after_by_before) | {
            pair.before for pair in matcher.possible_pairs
        }
        gone = {place for place in matcher.before_places if place not in kept}
        outermost = [
            (DefinitionPlace(place.file, definition.owner_address), place.address)
            for place, definition in matcher.before_places.items()
            if place in gone
            and DefinitionPlace(place.file, definition.owner_address) not in gone
            and not any(
                other.file == place.file
                and other.address.startswith(f"{place.address}.")
                for other in kept
            )
        ]
        for holder, addresses in grouped(outermost):
            for first in range(0, len(addresses), cls.most_together):
                yield cls(holder, addresses[first : first + cls.most_together])

    def apply(self, code: CodeBase) -> CodeBase | None:
        definitions = [
            code.definition(DefinitionPlace(self.holder.file, address))
            for address in self.addresses
        ]
        if any(one is None for one in definitions):
            return None
        edits: list[CharacterEdit] = []
        blocks = {id(one.block): one.block for one in definitions}
        for block in blocks.values():
            nodes = [one.node for one in definitions if one.block is block]
            removal = code.removal_edits(self.holder.file, block, nodes)
            if removal is None:
                return None
            edits += removal
        return code.edited({self.holder.file: edits})

    @property
    def sentence(self) -> str:
        names = ", ".join(quoted(one) for one in self.addresses)
        return f"Remove {names} from {self.holder.file.name}"

    def judge(self, transition: Transition) -> Judgement:
        mentioned = [
            name
            for address in self.addresses
            for name in (address.rpartition(".")[2].partition("@")[0],)
            if transition.repository.mentions_after(name)
        ]
        if mentioned:
            return Judgement(
                Effect.CHANGES, f"{listed(map(quoted, mentioned))} is still mentioned"
            )
        return Judgement(Effect.UNKNOWN, "nothing left mentions it by name")


# %% statements


class MoveStatements(Action):
    """
    Consecutive statements at another place, their code unchanged.
    """

    source: BlockPlace
    """
    The place before the first of them.
    """

    count: int
    """
    How many they are.
    """

    target: BlockPlace
    """
    Where they go, counted before they are moved.
    """

    beginning: str
    """
    How the first of them starts.
    """

    @classproperty
    def order(cls) -> int:
        return 75

    @classproperty
    def family(cls) -> Family:
        """
        Code goes elsewhere or is called otherwise.
        """
        return Family.REORGANISING

    @classproperty
    def fewest_tokens(cls) -> int:
        """
        The fewest words and signs moved statements must have, as shorter ones are alike
        by chance.
        """
        return 12

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        gone = [
            (code_of(block.before[index]), block, index)
            for block in recognition.aligned.blocks
            for index in block.only_before
            if not isinstance(block.before[index], (*DEFINITION_NODES, *IMPORT_NODES))
        ]
        new: dict[str, list[tuple[AlignedBlock, int]]] = {}
        for block in recognition.aligned.blocks:
            for index in block.only_after:
                new.setdefault(code_of(block.after[index]), []).append((block, index))
        used: set[tuple[int, int]] = set()
        for code, block, index in gone:
            if (id(block), index) in used or len(new.get(code, ())) != 1:
                continue
            other, other_index = new[code][0]
            count = 1
            while (
                index + count in block.only_before
                and other_index + count in other.only_after
                and code_of(block.before[index + count])
                == code_of(other.after[other_index + count])
            ):
                count += 1
            used |= {(id(block), index + offset) for offset in range(count)}
            moved = block.before[index : index + count]
            text = "\n".join(ast.unparse(one) for one in moved)
            if len(code_tokens(text)) < cls.fewest_tokens:
                continue
            place = block.before_place
            yield cls(
                BlockPlace(place.file, place.address, place.steps, index),
                count,
                other.insertion_place(other_index),
                text.split("\n")[0][:40],
            )

    def apply(self, code: CodeBase) -> CodeBase | None:
        block = code.block(self.source)
        indentation = code.indentation_in(self.target)
        if (
            block is None
            or indentation is None
            or self.source.index + self.count > len(block)
        ):
            return None
        moved = block[self.source.index : self.source.index + self.count]
        text = code.lines_of(self.source.file, moved, indentation - block[0].col_offset)
        removal = code.removal_edits(self.source.file, block, moved)
        insertion = code.insertion_edit(self.target, text)
        if removal is None or insertion is None:
            return None
        edits = {self.source.file: removal}
        edits.setdefault(self.target.file, []).append(insertion)
        return code.edited(edits)

    @property
    def sentence(self) -> str:
        source, target = self.source.holder, self.target.holder
        statements = counted(self.count, "statement")
        start = quoted(self.beginning)
        if source == target:
            return f"Move {statements} within {source.label}, starting {start}"
        return (
            f"Move {statements} from {source.label} to {target.label}, starting {start}"
        )

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(Effect.UNKNOWN, "the statements run at another moment")


class RemoveStatement(ActionInPlaces):
    """
    The same statement taken out in several places.
    """

    text: str
    """
    The statement on one line.
    """

    places: tuple[BlockPlace, ...]
    """
    The place before each, from the last in a file to the first.
    """

    @classproperty
    def order(cls) -> int:
        return 77

    @classproperty
    def fewest_places(cls) -> int:
        """
        Two, as one place alone only repeats the lines.
        """
        return 2

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        gone = (
            (
                ast.unparse(block.before[index]),
                BlockPlace(place.file, place.address, place.steps, index),
            )
            for block in recognition.aligned.blocks
            for place in (block.before_place,)
            for index in reversed(block.only_before)
            if not isinstance(block.before[index], (*DEFINITION_NODES, *IMPORT_NODES))
        )
        for text, places in grouped(gone):
            if len(places) >= cls.fewest_places and "\n" not in text:
                yield cls(text, places)

    def apply(self, code: CodeBase) -> CodeBase | None:
        edits: dict[PurePosixPath, list[CharacterEdit]] = {}
        blocks = grouped(
            ((place.file, place.address, place.steps), place.index)
            for place in self.places
        )
        for (path, address, steps), indexes in blocks:
            block = code.block(BlockPlace(path, address, steps, 0))
            if not block or max(indexes) >= len(block):
                return None
            statements = [block[index] for index in sorted(indexes)]
            if any(ast.unparse(one) != self.text for one in statements):
                return None
            removal = code.removal_edits(path, block, statements)
            if removal is None:
                return None
            edits.setdefault(path, []).extend(removal)
        return code.edited(edits)

    @property
    def sentence(self) -> str:
        holders = listed(place.holder.label for place in self.places)
        places = counted(len(self.places), "place")
        return f"Remove {quoted(self.text)} in {places} of {holders}"

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(Effect.CHANGES, "the statement no longer runs")


# %% functions made of statements


@dataclass(frozen=True)
class FunctionBody:
    """
    A function as the statements it holds and the value it returns at its end.
    """

    node: ast.FunctionDef | ast.AsyncFunctionDef
    """
    The function.
    """

    @cached_property
    def statements(self) -> list[ast.stmt]:
        """
        Its statements without its documentation.
        """
        body = self.node.body
        return body[1:] if ParsedSource.is_documentation(body[0]) else body

    @property
    def returned(self) -> ast.Return | None:
        """
        The ``return`` it ends with, if any.
        """
        last = self.statements[-1] if self.statements else None
        return last if isinstance(last, ast.Return) else None

    @property
    def before_return(self) -> list[ast.stmt]:
        """
        Its statements without that ``return``.
        """
        return self.statements[:-1] if self.returned else self.statements

    @staticmethod
    def calls(statement: ast.stmt, name: str) -> bool:
        """
        :param statement: A statement.
        :param name: A function's name.
        :return: Whether the statement calls something of that name.
        """
        return any(
            isinstance(one, ast.Call) and ParsedSource.referenced_name(one.func) == name
            for one in ast.walk(statement)
        )


@dataclass(frozen=True)
class StatementRun:
    """
    Statements of one version that are the body of a function of the other.
    """

    block: AlignedBlock
    """
    The block holding them.
    """

    index: int
    """
    The index of the first.
    """

    count: int
    """
    How many they are.
    """

    ends_in_value: bool = False
    """
    Whether the function returns the value the last statement assigns.
    """

    @staticmethod
    def found(
        block: AlignedBlock,
        statements: list[ast.stmt],
        differing: tuple[int, ...],
        body: FunctionBody,
        fewest_tokens: int,
    ) -> StatementRun | None:
        """
        :param block: A block of both versions.
        :param statements: The block's statements in one of them.
        :param differing: The indexes of those the other version does not hold.
        :param body: The function to look for.
        :param fewest_tokens: The fewest words and signs its statements must have.
        :return: Where the block holds its statements one after the other, all differing;
            its ``return`` may be left out, or stand there as an assignment.
        """
        returned = body.returned
        forms = [(body.statements, None), (body.before_return, None)]
        if returned is not None and returned.value is not None:
            forms.insert(1, (body.before_return, code_of(returned.value)))
        for wanted, value in forms:
            codes = [code_of(one) for one in wanted]
            text = "\n".join(
                ast.unparse(one) for one in (body.statements if value else wanted)
            )
            if len(code_tokens(text)) < fewest_tokens:
                continue
            count = len(codes) + bool(value)
            for index in differing:
                run = range(index, index + count)
                if not set(run) <= set(differing):
                    continue
                if codes != [code_of(statements[one]) for one in run[: len(codes)]]:
                    continue
                last = statements[run[-1]]
                if value and not (
                    isinstance(last, ast.Assign) and code_of(last.value) == value
                ):
                    continue
                return StatementRun(block, index, count, bool(value))
        return None


class FunctionBoundary(Action):
    """
    Statements that go into a function of their own, or out of one.
    """

    @classproperty
    def family(cls) -> Family:
        """
        Code goes elsewhere or is called otherwise.
        """
        return Family.REORGANISING

    @classproperty
    def fewest_tokens(cls) -> int:
        """
        The fewest words and signs the statements must have.
        """
        return 12

    @property
    @abstractmethod
    def function(self) -> str:
        """
        The address of the function that appears or goes away.
        """

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(
            Effect.UNKNOWN,
            "whether every variable still reaches the statements is not checked",
        )


class ExtractFunction(FunctionBoundary):
    """
    Statements of a function made a new function that is called in their place.
    """

    source: BlockPlace
    """
    The place before the first of the statements.
    """

    count: int
    """
    How many they are.
    """

    ends_in_value: bool
    """
    Whether the function returns the value the last of them assigns.
    """

    target: BlockPlace
    """
    Where the new function goes, counted before the change.
    """

    header: str
    """
    The new function's line up to its colon, without decorators.
    """

    decorators: tuple[str, ...]
    """
    Its decorators, without their ``@``.
    """

    call: str
    """
    The statement put in place of the statements.
    """

    returned: str
    """
    The ``return`` added at the function's end, empty for none.
    """

    @classproperty
    def order(cls) -> int:
        return 35

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        matcher = recognition.matcher
        known = set(matcher.after_by_before.values())
        places = HeadPlaces(recognition)
        for place, definition in matcher.after_places.items():
            if place in known or not definition.is_function:
                continue
            target = places.place_of(place, definition.node)
            body = FunctionBody(definition.node)
            if target is None:
                continue
            if not body.statements:
                continue
            for block in recognition.aligned.blocks:
                calls = [
                    block.after[index]
                    for index in block.differing_after
                    if FunctionBody.calls(block.after[index], definition.name)
                ]
                if not calls:
                    continue
                run = StatementRun.found(
                    block,
                    block.before,
                    block.differing_before,
                    body,
                    cls.fewest_tokens,
                )
                if run is None:
                    continue
                source = block.before_place
                adds_return = body.returned and run.count == len(body.before_return)
                yield cls(
                    BlockPlace(source.file, source.address, source.steps, run.index),
                    run.count,
                    run.ends_in_value,
                    target,
                    cls.header_of(definition.node),
                    tuple(ast.unparse(one) for one in definition.node.decorator_list),
                    ast.unparse(calls[0]),
                    ast.unparse(body.returned) if adds_return else "",
                )

    @staticmethod
    def header_of(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
        """
        :param node: A function.
        :return: Its line from ``def`` up to its colon, on one line.
        """
        bare = type(node)(**{**vars(node), "body": [ast.Pass()], "decorator_list": []})
        return ast.unparse(bare).split("\n")[0].removesuffix(":")

    @property
    def function(self) -> str:
        name = self.header.split("(")[0].split()[-1]
        holder = self.target.address
        return f"{holder}.{name}" if holder else name

    def apply(self, code: CodeBase) -> CodeBase | None:
        block = code.block(self.source)
        if self.target.file not in code.files:
            return None
        outer = code.indentation_in(self.target)
        if (
            block is None
            or outer is None
            or self.source.index + self.count > len(block)
        ):
            return None
        moved = block[self.source.index : self.source.index + self.count]
        margin = " " * outer
        source = code.files[self.source.file]
        kept = moved[:-1] if self.ends_in_value else moved
        text = "".join(f"{margin}@{one}\n" for one in self.decorators)
        text += f"{margin}{self.header}:\n"
        if kept:
            text += code.lines_of(
                self.source.file, kept, outer + 4 - block[0].col_offset
            )
        if self.ends_in_value:
            text += f"{margin}    return {source.written(moved[-1].value)}\n"
        if self.returned:
            text += f"{margin}    {self.returned}\n"
        insertion = code.definition_insertion(self.target, text)
        removal = code.removal_edits(self.source.file, block, moved)
        if insertion is None or removal is None:
            return None
        inner = " " * block[0].col_offset
        call = "".join(f"{inner}{line}\n" for line in self.call.split("\n"))
        first, *others = removal
        edits = {
            self.source.file: [
                CharacterEdit(first.span, call),
                *(CharacterEdit(one.span, "") for one in others),
            ]
        }
        edits[self.target.file] = (
            edits.get(self.target.file, []) + insertion[self.target.file]
        )
        return code.edited(edits)

    @property
    def sentence(self) -> str:
        decorated = "".join(f"@{one} " for one in self.decorators)
        text = (
            f"Extract {counted(self.count, 'statement')} of {self.source.holder.label} "
            f"into new {quoted(decorated + self.header)}, called as {quoted(self.call)}"
        )
        return f"{text}, ending in {quoted(self.returned)}" if self.returned else text


class InlineFunction(FunctionBoundary):
    """
    A function's statements put in place of a call of it, and the function taken out.
    """

    source: DefinitionPlace
    """
    The function.
    """

    count: int
    """
    How many of its statements are kept, from the first after its documentation.
    """

    ends_in_value: bool
    """
    Whether the last of them, a ``return``, becomes the value the call was assigned to.
    """

    target: BlockPlace
    """
    The place before the statement calling it.
    """

    @classproperty
    def order(cls) -> int:
        return 36

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        matcher = recognition.matcher
        for place, definition in matcher.before_places.items():
            if place in matcher.after_by_before or not definition.is_function:
                continue
            body = FunctionBody(definition.node)
            if not body.statements:
                continue
            for block in recognition.aligned.blocks:
                calls = [
                    index
                    for index in block.differing_before
                    if FunctionBody.calls(block.before[index], definition.name)
                ]
                if not calls:
                    continue
                run = StatementRun.found(
                    block,
                    block.after,
                    block.differing_after,
                    body,
                    cls.fewest_tokens,
                )
                if run is None:
                    continue
                target = block.before_place
                yield cls(
                    place,
                    run.count,
                    run.ends_in_value,
                    BlockPlace(target.file, target.address, target.steps, calls[0]),
                )

    @property
    def function(self) -> str:
        return self.source.address

    def apply(self, code: CodeBase) -> CodeBase | None:
        definition = code.definition(self.source)
        block = code.block(self.target)
        if definition is None or not block or self.target.index >= len(block):
            return None
        statements = FunctionBody(definition.node).statements[: self.count]
        kept = statements[:-1] if self.ends_in_value else statements
        shift = block[0].col_offset - statements[0].col_offset
        text = code.lines_of(self.source.file, kept, shift) if kept else ""
        if self.ends_in_value:
            calling = block[self.target.index]
            last = statements[-1]
            if not (isinstance(calling, ast.Assign) and isinstance(last, ast.Return)):
                return None
            targets = "".join(
                f"{code.files[self.target.file].written(one)} = "
                for one in calling.targets
            )
            value = code.files[self.source.file].written(last.value)
            text += f"{' ' * block[0].col_offset}{targets}{value}\n"
        taken_out = code.removal_edits(
            self.source.file, definition.block, [definition.node]
        )
        call = code.removal_edits(self.target.file, block, [block[self.target.index]])
        if taken_out is None or call is None:
            return None
        edits = {self.source.file: taken_out}
        edits.setdefault(self.target.file, []).append(CharacterEdit(call[0].span, text))
        return code.edited(edits)

    @property
    def sentence(self) -> str:
        return (
            f"Inline {quoted(self.source.address)}: {counted(self.count, 'statement')} "
            f"of it replace its call in {self.target.holder.label}"
        )
