"""
Names replaced by other names wherever they are used.
"""

from __future__ import annotations

import ast
from abc import abstractmethod
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel

from semantic_diff.action import (
    Action,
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
from semantic_diff.alignment import assigned_name
from semantic_diff.code_base import CodeBase, DefinitionPlace
from semantic_diff.definitions import MODULE_ADDRESS
from semantic_diff.identifiers import NameOccurrence, NameRole
from semantic_diff.source_file import FUNCTION_NODES, CharacterEdit, DefinitionNode

TEXT_ROLES = frozenset({NameRole.PROSE, NameRole.STRING})
"""
The roles outside the code itself.
"""

SCOPE_READERS = frozenset(
    {"locals", "globals", "vars", "eval", "exec", "dir", "getattr", "setattr"}
)
"""
The functions that can look a variable up by its name.
"""

HARMLESS_DECORATORS = frozenset(
    {"staticmethod", "classmethod", "property", "abstractmethod", "override"}
)
"""
The decorators that do nothing with the name of what they decorate.
"""

PLAIN_BASES = frozenset({"ABC", "object"})
"""
The base classes that call no method of a subclass by its name.
"""

COLLECTED_PREFIXES = ("test", "Test", "pytest_", "setup", "teardown")
"""
The beginnings of names a test runner looks for.
"""

# %% where a rename applies


class RenamedScope(ValidatedJSONModel):
    """
    One definition in which a name is replaced.
    """

    place: DefinitionPlace
    """
    The definition, before the rename.
    """

    roles: tuple[NameRole, ...]
    """
    The parts the name plays that are replaced there, every one of them.
    """


@dataclass(frozen=True)
class RenameScopes:
    """
    Finds the definitions in which the head replaced one name by another everywhere.
    """

    recognition: Recognition
    """
    The state beside the head.
    """

    old: str
    """
    The name replaced.
    """

    new: str
    """
    The name replacing it.
    """

    def found(
        self, roles: frozenset[NameRole], within: DefinitionPlace | None = None
    ) -> Iterator[RenamedScope]:
        """
        :param roles: The parts the name may play.
        :param within: The definition to stay in, ``None`` for all files.
        :return: The definitions, each with the parts that are replaced there.
        """
        state = self.recognition.state
        paths = sorted(state.files) if within is None else [within.file]
        for path in paths:
            table = state.occurrences(path)
            if table is None:
                continue
            places = grouped(
                (occurrence.address, occurrence)
                for occurrence in table.by_name.get(self.old, ())
                if occurrence.role in roles
                and (within is None or self.is_inside(occurrence.address, within))
            )
            for address, occurrences in places:
                place = DefinitionPlace(path, address)
                agreeing = self.agreeing_roles(place, occurrences)
                if agreeing:
                    yield RenamedScope(place, agreeing)

    @staticmethod
    def is_inside(address: str, holder: DefinitionPlace) -> bool:
        """
        :param address: An address.
        :param holder: A definition of the same file.
        :return: Whether the address is that of the definition or of one in it.
        """
        return f"{address}.".startswith(f"{holder.address}.") or not holder.address

    def agreeing_roles(
        self, place: DefinitionPlace, occurrences: tuple[NameOccurrence, ...]
    ) -> tuple[NameRole, ...]:
        """
        :param place: A definition of the state.
        :param occurrences: Where it writes the old name.
        :return: The parts in which the head's version has the new name instead, and the
            old one nowhere.
        """
        recognition = self.recognition
        after = (
            place
            if place.address == MODULE_ADDRESS
            else recognition.matcher.after_by_before.get(place)
        )
        head_table = recognition.head.occurrences(after.file) if after else None
        if head_table is None:
            return ()
        state_table = recognition.state.occurrences(place.file)
        agreeing: list[NameRole] = []
        for role in NameRole:
            if not any(one.role is role for one in occurrences):
                continue
            left = self.count(head_table.by_name.get(self.old, ()), after, role)
            gained = self.count(
                head_table.by_name.get(self.new, ()), after, role
            ) - self.count(state_table.by_name.get(self.new, ()), place, role)
            if left == 0 and gained > 0:
                agreeing.append(role)
        return tuple(agreeing)

    @staticmethod
    def count(
        occurrences: Iterable[NameOccurrence], place: DefinitionPlace, role: NameRole
    ) -> int:
        """
        :param occurrences: Places a name is written in a file.
        :param place: A definition of the file.
        :param role: A part a name plays.
        :return: How many of them are in the definition with that part.
        """
        return sum(
            one.address == place.address and one.role is role for one in occurrences
        )


# %% renames


class Rename(Action):
    """
    A name replaced in every part it plays in some definitions.
    """

    old: str
    """
    The name replaced.
    """

    new: str
    """
    The name replacing it.
    """

    subject: str
    """
    What the name stands for, as the sentence calls it.
    """

    owners: tuple[DefinitionPlace, ...]
    """
    What holds the thing renamed, before the rename.
    """

    scopes: tuple[RenamedScope, ...]
    """
    Where the name is replaced.
    """

    place_count: int
    """
    In how many places of the code it is replaced, comments and strings left out.
    """

    @classproperty
    def family(cls) -> Family:
        """
        Code goes elsewhere or is called otherwise.
        """
        return Family.REORGANISING

    @classproperty
    @abstractmethod
    def roles(cls) -> frozenset[NameRole]:
        """
        The parts a name of this kind plays.
        """

    @classmethod
    def from_scopes(
        cls,
        recognition: Recognition,
        names: tuple[str, str],
        subject: str,
        owners: tuple[DefinitionPlace, ...],
        scopes: Iterable[RenamedScope],
    ) -> Iterator[Rename]:
        """
        :param recognition: The state beside the head.
        :param names: The old name and the new one.
        :param subject: What the name stands for.
        :param owners: What holds the thing renamed.
        :param scopes: Where the name is replaced.
        :return: The rename also in comments and strings, then the one in code alone.
        """
        merged = {
            place: tuple(dict.fromkeys(role for roles in groups for role in roles))
            for place, groups in grouped((one.place, one.roles) for one in scopes)
        }
        in_code = {
            place: kept
            for place, roles in merged.items()
            if (kept := tuple(role for role in roles if role not in TEXT_ROLES))
        }
        for chosen in (merged, in_code):
            rename = cls(
                *names,
                subject,
                owners,
                tuple(RenamedScope(place, roles) for place, roles in chosen.items()),
                0,
            )
            count = sum(
                one.role not in TEXT_ROLES
                for places in rename.replaced(recognition.state).values()
                for one in places
            )
            if count:
                yield cls(*names, subject, owners, rename.scopes, count)

    def replaced(self, code: CodeBase) -> dict[DefinitionPlace, list[NameOccurrence]]:
        """
        :param code: The code before the rename.
        :return: The places the name is replaced, by the definition of each scope.
        """
        found: dict[DefinitionPlace, list[NameOccurrence]] = {}
        for scope in self.scopes:
            table = code.occurrences(scope.place.file) if code.files else None
            found[scope.place] = [
                one
                for one in (table.by_name.get(self.old, ()) if table else ())
                if one.address == scope.place.address and one.role in scope.roles
            ]
        return found

    def apply(self, code: CodeBase) -> CodeBase | None:
        if any(scope.place.file not in code.files for scope in self.scopes):
            return None
        edits: dict = {}
        for place, occurrences in self.replaced(code).items():
            edits.setdefault(place.file, []).extend(
                CharacterEdit(one.span, self.new) for one in occurrences
            )
        return code.edited(edits)

    @property
    def text_scopes(self) -> tuple[RenamedScope, ...]:
        """
        The scopes in which comments, documentation or strings are changed too.
        """
        return tuple(one for one in self.scopes if TEXT_ROLES & set(one.roles))

    @property
    def replaces_strings(self) -> bool:
        """
        Whether it changes a string that is a value.
        """
        return any(NameRole.STRING in scope.roles for scope in self.scopes)

    @property
    def sentence(self) -> str:
        owners = listed(owner.label for owner in self.owners)
        text = f"Rename {self.subject} {quoted(self.old)}"
        if owners:
            text += f" of {owners}"
        text += f" to {quoted(self.new)} in {counted(self.place_count, 'place')}"
        if self.replaces_strings:
            return f"{text}, also in strings"
        return f"{text}, also in comments" if self.text_scopes else text


class RenameDefinition(Rename):
    """
    A function, method or class with another name.
    """

    @classproperty
    def order(cls) -> int:
        return 20

    @classproperty
    def roles(cls) -> frozenset[NameRole]:
        return frozenset(NameRole) - {NameRole.KEYWORD}

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        renamed = (
            (
                (
                    before.name,
                    after.name,
                    "class"
                    if not before.is_function
                    else "method"
                    if before.is_method
                    else "function",
                ),
                pair.before,
            )
            for pair in recognition.matcher.pairs
            for before in (recognition.state.definition(pair.before),)
            for after in (recognition.head.definition(pair.after),)
            if before.name != after.name
        )
        for (old, new, subject), places in grouped(renamed):
            roles = cls.roles
            if subject == "method":
                roles -= {NameRole.VARIABLE, NameRole.IMPORTED}
            scopes = RenameScopes(recognition, old, new).found(roles)
            owners = tuple(
                DefinitionPlace(place.file, definition.owner_address)
                for place in places
                for definition in (recognition.state.definition(place),)
            )
            yield from cls.from_scopes(recognition, (old, new), subject, owners, scopes)

    def judge(self, transition: Transition) -> Judgement:
        nodes = [
            definition.node
            for owner in self.owners
            for table in (transition.before.definitions(owner.file),)
            for definition in table.by_address.values()
            if definition.name == self.old and definition.owner_address == owner.address
        ]
        doubt = self.doubt(nodes, transition)
        if doubt:
            return Judgement(Effect.UNKNOWN, doubt)
        return Judgement(
            Effect.KEEPS,
            f"nobody outside the repository uses {quoted(self.old)}, and nothing shows "
            "it or looks it up as text",
        )

    def doubt(self, nodes: list[DefinitionNode], transition: Transition) -> str | None:
        """
        :param nodes: The definitions renamed.
        :param transition: The code around the rename.
        :return: What may make the rename change behaviour, ``None`` when nothing found
            does.
        """
        repository = transition.repository
        if self.replaces_strings:
            return "a string that is a value changes with it"
        if repository.mentions_after(self.old):
            return f"{quoted(self.old)} is still mentioned in the repository"
        if repository.mentions_before(self.new):
            return f"{quoted(self.new)} was in the repository before"
        if self.old.startswith("__") or self.new.startswith("__"):
            return "Python itself treats such names in its own way"
        if any(
            self.old.startswith(prefix) != self.new.startswith(prefix)
            for prefix in COLLECTED_PREFIXES
        ):
            return "a test runner finds functions and classes by such names"
        pieces = [index for index, sign in enumerate(self.old) if sign == "_" and index]
        for index in pieces:
            start, end = self.old[: index + 1], self.old[index:]
            if any(
                repository.holds_before(text)
                for text in (f'"{start}', f"'{start}", f'{end}"', f"{end}'")
            ):
                return "the repository builds such names from pieces of text"
        for node in nodes:
            if self.decorator_names(node) - HARMLESS_DECORATORS:
                return "a decorator may use the name"
            if isinstance(node, ast.ClassDef) and not self.is_plain(node):
                return "a base class may use the name of the class"
        for owner in self.owners:
            definition = transition.before.definition(owner)
            if definition and not (
                isinstance(definition.node, ast.ClassDef)
                and self.is_plain(definition.node)
            ):
                return "a base class may call the method by its name"
        return None

    @staticmethod
    def decorator_names(node: DefinitionNode) -> set[str]:
        """
        :param node: A definition.
        :return: Its decorators as written.
        """
        return {
            ast.unparse(one).removeprefix("abc.").removeprefix("typing.")
            for one in node.decorator_list
        }

    @staticmethod
    def is_plain(node: ast.ClassDef) -> bool:
        """
        :param node: A class.
        :return: Whether it has no base, metaclass or decorator that may use its names.
        """
        return (
            not node.keywords
            and not node.decorator_list
            and all(
                ast.unparse(base).removeprefix("abc.") in PLAIN_BASES
                for base in node.bases
            )
        )


class RenameParameter(Rename):
    """
    A parameter with another name, in the function and in the calls passing it by name.
    """

    @classproperty
    def order(cls) -> int:
        return 21

    @classproperty
    def roles(cls) -> frozenset[NameRole]:
        return frozenset({NameRole.VARIABLE, NameRole.PROSE})

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        renamed: list[tuple[tuple[str, str], DefinitionPlace]] = []
        for pair in recognition.matcher.pairs:
            before = recognition.state.definition(pair.before).node
            after = recognition.head.definition(pair.after).node
            if isinstance(before, FUNCTION_NODES) and isinstance(after, FUNCTION_NODES):
                renamed += (
                    (names, pair.before)
                    for names in cls.renamed_parameters(before.args, after.args)
                )
        for (old, new), places in grouped(renamed):
            scopes = RenameScopes(recognition, old, new)
            yield from cls.from_scopes(
                recognition,
                (old, new),
                "parameter",
                places,
                (
                    *(
                        scope
                        for place in places
                        for scope in scopes.found(cls.roles, place)
                    ),
                    *scopes.found(frozenset({NameRole.KEYWORD})),
                ),
            )

    @staticmethod
    def renamed_parameters(
        before: ast.arguments, after: ast.arguments
    ) -> Iterator[tuple[str, str]]:
        """
        :param before: The parameters of a function of the state.
        :param after: Those of the head's version.
        :return: The old and new name of each one renamed: those left on both sides,
            taken in order, when there are as many.
        """
        first, second = (
            [one for one in ast.walk(arguments) if isinstance(one, ast.arg)]
            for arguments in (before, after)
        )
        names = {one.arg for one in first}, {one.arg for one in second}
        gone = [one for one in first if one.arg not in names[1]]
        new = [one for one in second if one.arg not in names[0]]
        if len(gone) == len(new):
            yield from (
                (one.arg, other.arg) for one, other in zip(gone, new, strict=True)
            )

    def judge(self, transition: Transition) -> Judgement:
        repository = transition.repository
        doubt = None
        for place in self.owners:
            definition = transition.before.definition(place)
            node, owner = definition.node, definition.owner
            if RenameDefinition.decorator_names(node) - HARMLESS_DECORATORS:
                doubt = "a decorator may read the names of the parameters"
            elif (
                owner is not None
                and isinstance(owner.node, ast.ClassDef)
                and not RenameDefinition.is_plain(owner.node)
            ):
                doubt = "a base class may pass the parameter by its name"
            elif node.name.startswith("test"):
                doubt = "a test runner may fill the parameter by its name"
            elif node.args.kwarg is not None:
                doubt = "the function collects arguments of any name"
            elif VariableUse(node).doubt(self.old, self.new):
                doubt = VariableUse(node).doubt(self.old, self.new)
        if repository.mentions_after(self.old):
            doubt = f"{quoted(self.old)} is still mentioned, maybe in a call"
        if doubt:
            return Judgement(Effect.UNKNOWN, doubt)
        return Judgement(
            Effect.KEEPS,
            f"nobody outside the repository passes {quoted(self.old)} by name",
        )


@dataclass(frozen=True)
class VariableUse:
    """
    How the code of one function uses its variables.
    """

    node: DefinitionNode
    """
    The function.
    """

    def doubt(self, old: str, new: str) -> str | None:
        """
        :param old: A variable of the function.
        :param new: The name it gets.
        :return: What may make the rename change behaviour, ``None`` when nothing does.
        """
        for node in ast.walk(self.node):
            match node:
                case ast.Name(id=name) | ast.arg(arg=name) if name == new:
                    return f"{quoted(new)} was used in the function before"
                case ast.Name(id=name) if name in SCOPE_READERS:
                    return f"{quoted(name)} may look the variable up by its name"
                case ast.Global(names=names) | ast.Nonlocal(names=names) if (
                    old in names or new in names
                ):
                    return "the variable is shared with code outside the function"
                case (
                    ast.FunctionDef(name=name)
                    | ast.AsyncFunctionDef(name=name)
                    | ast.ClassDef(name=name)
                    | ast.alias(name=name)
                    | ast.alias(asname=name)
                    | ast.ExceptHandler(name=name)
                    | ast.MatchAs(name=name)
                    | ast.MatchStar(name=name)
                ) if name in {old, new}:
                    return "the name is bound in another way too"
                case ast.Constant(value=str(text)) if (
                    f"{old}=" in text.replace(" ", "") or f"@{old}" in text
                ):
                    return "a string holds the name of the variable"
        return None


class RenameVariable(Rename):
    """
    A local variable of a function with another name.
    """

    @classproperty
    def order(cls) -> int:
        return 22

    @classproperty
    def roles(cls) -> frozenset[NameRole]:
        return frozenset({NameRole.VARIABLE, NameRole.PROSE})

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        renamed: list[tuple[tuple[str, str], DefinitionPlace]] = []
        votes: dict[DefinitionPlace, Counter[tuple[str, str]]] = {}
        for comparison in recognition.aligned.comparisons:
            for one in comparison.nodes:
                match one.before, one.after:
                    case ast.Name(id=old), ast.Name(id=new):
                        votes.setdefault(one.holder, Counter())[old, new] += 1
        for place, counts in votes.items():
            definition = recognition.state.definition(place)
            head_place = recognition.matcher.after_by_before.get(place)
            if definition is None or not definition.is_function or head_place is None:
                continue
            bound = cls.bound_names(definition.node)
            head_bound = cls.bound_names(recognition.head.definition(head_place).node)
            for (old, new), _ in counts.most_common():
                if (
                    old in bound
                    and old not in head_bound
                    and new in head_bound
                    and new not in bound
                ):
                    renamed.append(((old, new), place))
        for (old, new), places in grouped(renamed):
            scopes = RenameScopes(recognition, old, new)
            yield from cls.from_scopes(
                recognition,
                (old, new),
                "variable",
                places,
                (scope for place in places for scope in scopes.found(cls.roles, place)),
            )

    @staticmethod
    def bound_names(node: DefinitionNode) -> set[str]:
        """
        :param node: A function.
        :return: The names it assigns, functions in it left out of the search but not of
            the names.
        """
        return {
            one.id
            for one in ast.walk(node)
            if isinstance(one, ast.Name) and isinstance(one.ctx, ast.Store)
        }

    def judge(self, transition: Transition) -> Judgement:
        for place in self.owners:
            node = transition.before.definition(place).node
            doubt = VariableUse(node).doubt(self.old, self.new)
            changed = transition.after.definitions(place.file)
            left = any(
                isinstance(one, ast.Name) and one.id == self.old
                for definition in changed.by_address.values()
                if definition.address == place.address
                for one in ast.walk(definition.node)
            )
            if left:
                doubt = f"{quoted(self.old)} is still used in the function"
            if doubt:
                return Judgement(Effect.UNKNOWN, doubt)
        return Judgement(Effect.KEEPS, "nothing looks the variable up by its name")


class RenameMember(Rename):
    """
    A field, attribute or module value with another name.
    """

    @classproperty
    def order(cls) -> int:
        return 23

    @classproperty
    def roles(cls) -> frozenset[NameRole]:
        return frozenset(NameRole) - {NameRole.DEFINED}

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        votes: Counter[tuple[str, str, str]] = Counter()
        owners: dict[tuple[str, str, str], dict[DefinitionPlace, None]] = {}
        for old, new, subject, owner in cls.candidates(recognition):
            votes[old, new, subject] += 1
            owners.setdefault((old, new, subject), {})[owner] = None
        for (old, new, subject), _ in votes.most_common():
            roles = cls.roles
            if subject == "attribute":
                roles -= {NameRole.VARIABLE, NameRole.IMPORTED}
            scopes = RenameScopes(recognition, old, new).found(roles)
            yield from cls.from_scopes(
                recognition,
                (old, new),
                subject,
                tuple(owners[old, new, subject]),
                scopes,
            )

    @staticmethod
    def candidates(
        recognition: Recognition,
    ) -> Iterator[tuple[str, str, str, DefinitionPlace]]:
        """
        :param recognition: The state beside the head.
        :return: The old name, the new one, what it stands for and what holds it, for
            each two names assigned in the same place of a class, a module or a method's
            first parameter.
        """
        for comparison in recognition.aligned.comparisons:
            for one in comparison.nodes:
                match one.before, one.after:
                    case (
                        ast.Attribute(value=ast.Name(id=owner), attr=old),
                        ast.Attribute(value=ast.Name(id=other), attr=new),
                    ) if owner == other and isinstance(one.before.ctx, ast.Store):
                        address = one.holder.address.rpartition(".")[0]
                        place = DefinitionPlace(one.holder.file, address)
                        yield old, new, "attribute", place
        for block in recognition.aligned.blocks:
            holder = recognition.state.definition(block.before_place.holder)
            if holder is not None and holder.is_function:
                continue
            gone = [
                (name, block.before[index])
                for index in block.only_before
                if (name := assigned_name(block.before[index]))
            ]
            new_ones = [
                (name, block.after[index])
                for index in block.only_after
                if (name := assigned_name(block.after[index]))
            ]
            yield from (
                (old, new, "field" if holder else "value", block.before_place.holder)
                for old, statement in gone
                for new, other in new_ones
                if RenameMember.has_same_value(statement, other)
            )
        for comparison in recognition.aligned.comparisons:
            holder = recognition.state.definition(comparison.holder)
            if holder is not None and holder.is_function:
                continue
            before = assigned_name(comparison.statement)
            after = assigned_name(comparison.head_statement)
            if before and after and before != after:
                yield (
                    before,
                    after,
                    "field" if holder else "value",
                    comparison.holder,
                )

    @staticmethod
    def has_same_value(before: ast.stmt, after: ast.stmt) -> bool:
        """
        :param before: An assignment.
        :param after: Another one.
        :return: Whether both assign the same value, and one that tells it apart from
            others.
        """
        if type(before) is not type(after) or before.value is None:
            return False
        return ast.dump(before.value) == ast.dump(after.value) and len(
            ast.unparse(before.value)
        ) > len("None ")

    def judge(self, transition: Transition) -> Judgement:
        repository = transition.repository
        if self.replaces_strings:
            doubt = "a string that is a value changes with it"
        elif repository.mentions_after(self.old):
            doubt = f"{quoted(self.old)} is still mentioned in the repository"
        elif repository.mentions_before(self.new):
            doubt = f"{quoted(self.new)} was in the repository before"
        elif self.subject == "field":
            doubt = "the class may show its fields or read them by name"
        elif any(
            definition is not None
            and isinstance(definition.node, ast.ClassDef)
            and not RenameDefinition.is_plain(definition.node)
            for owner in self.owners
            for definition in (transition.before.definition(owner),)
        ):
            doubt = "a base class or decorator may use the attribute"
        else:
            return Judgement(
                Effect.KEEPS,
                f"nobody outside the repository uses {quoted(self.old)}, and nothing "
                "looks it up as text",
            )
        return Judgement(Effect.UNKNOWN, doubt)
