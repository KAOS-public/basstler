"""
Moving a field several classes repeat into a mixin they inherit.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.definitions import (
    Attribute,
    ClassDefinition,
    ModuleDefinition,
    StaticTruth,
)
from basstler.code_catalogue.references import DefinitionPlace
from basstler.cross_file_rules.calls import CallReader, CallSite, ResolutionGap
from basstler.cross_file_rules.edits import FixPlan, Refusal, SourceEdit, SourceText
from basstler.cross_file_rules.repeated_field import (
    MIXIN_PREFIX,
    FieldDeclaration,
    RepeatedField,
    RepeatedFieldRule,
)
from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.cross_file_rules.rule import HitPlace

CALLS_APPLYING_A_CLASS = frozenset({"map", "starmap"})
"""
The functions making an instance of a class they are passed, by position.
"""


class MixinRefusal(StrEnum):
    """
    Why a class goes on declaring a field itself.
    """

    OTHER_DOCUMENTATION = "its documentation of the field differs from the mixin's"
    """
    Which of the two says what the field means is for a person to decide.
    """

    DEFAULT = "the field has a default, which no field without one may follow"
    """
    A mixin's fields come before the class's own.
    """

    MIXED_FROZENNESS = "it is mutable and another class sharing the field is frozen"
    """
    A frozen dataclass and a mutable one cannot inherit each other.
    """

    POSITIONAL_CONSTRUCTION = (
        "a call makes it by position, which would mean another field"
    )
    """
    The field's place among the initializer's parameters changes.
    """

    WRITTEN_ORDER = "the order of the keys it is written with would change"
    """
    A payload model writes its fields in order.
    """

    MATCHED_BY_POSITION = "a pattern matches its fields by position"
    """
    The field's place among them changes.
    """

    KEYWORDS_ONLY = "it takes its fields by keyword only, which the mixin would not"
    """
    A field moved out would follow those with a default.
    """

    MIXIN_IN_SUBCLASS = "a class below it already inherits the mixin"
    """
    Python may find no order for the classes the subclass inherits.
    """

    COMPARED_IN_ORDER = "its instances are ordered by its fields"
    """
    Moving a field changes which instance comes first.
    """

    NOT_AT_TOP_LEVEL = "it is defined within another statement"
    """
    The mixin's name may mean something else there.
    """

    NO_SHARED_MODULE = (
        "no module of the repository is known to be imported by every class"
    )
    """
    The field's type is no class of the repository, and the classes are in several files.
    """

    NOT_IMPORTED = "its file does not import the module the mixin belongs in"
    """
    A new import may close a cycle.
    """

    NAME_TAKEN = "the module already defines the mixin's name as something else"
    """
    The mixin needs another name.
    """

    ANOTHER_MIXIN = "it gets another mixin first; run the fix again on the result"
    """
    The place of a field is worked out one mixin at a time.
    """

    ALONE = "no second class can inherit the mixin"
    """
    A mixin one class inherits removes no repetition.
    """


# %% where the mixin goes


@dataclass(frozen=True)
class MixinPlace:
    """
    The mixin a group of classes gets.
    """

    name: str
    """
    Its name.
    """

    file: PurePosixPath
    """
    The file holding it.
    """

    module: str
    """
    The dotted path of that file.
    """

    is_new: bool
    """
    Whether it is still to be written.
    """

    before_line: int = 0
    """
    The line a new one is written before.
    """


# %% one repetition


@dataclass(frozen=True)
class FieldExtraction:
    """
    Decides which classes repeating a field can inherit it.
    """

    code: RepositoryCode
    """
    The repository.
    """

    repeated: RepeatedField
    """
    The field with the classes declaring it.
    """

    construction_calls: Mapping[DefinitionPlace, tuple[CallSite, ...]]
    """
    The calls making an instance of each class by position.
    """

    matched_by_position: frozenset[str]
    """
    The names of the classes whose fields a pattern matches by position.
    """

    # %%% where the mixin goes

    @cached_property
    def place(self) -> MixinPlace | MixinRefusal:
        """
        The mixin, or why there is no place for one.
        """
        if self.repeated.mixin is not None:
            owner = self.repeated.mixin.owner
            return MixinPlace(owner.name, owner.file, owner.module, is_new=False)
        first = self.repeated.declarations[0]
        words = first.attribute.name.split("_")
        name = MIXIN_PREFIX + "".join(word.capitalize() for word in words)
        owners = [one.owner for one in self.repeated.declarations]
        in_file = {owner.file for owner in owners}
        if len(in_file) == 1:
            earliest = min(owners, key=lambda owner: owner.lines.first)
            place = MixinPlace(
                name,
                earliest.file,
                earliest.module,
                is_new=True,
                before_line=earliest.lines.first,
            )
        else:
            holder = self.type_class
            if holder is None:
                return MixinRefusal.NO_SHARED_MODULE
            place = MixinPlace(
                name,
                holder.file,
                holder.module,
                is_new=True,
                before_line=holder.lines.last + 1,
            )
        taken = DefinitionPlace(f"{place.module}.{name}", place.file)
        return MixinRefusal.NAME_TAKEN if taken in self.code.by_place else place

    @property
    def type_class(self) -> ClassDefinition | None:
        """
        The one class of the repository, at a file's top level, the field's annotation
        names.
        """
        declared = self.repeated.declarations[0].attribute.declared_type
        if len(declared.references) != 1:
            return None
        reference = declared.references[0]
        found = reference.place and self.code.hierarchy.by_place.get(reference.place)
        text = declared.text.removesuffix(" | None")
        if found is None or text != found.name or found.owner != found.module:
            return None
        return found

    # %%% what a class allows

    def statement(self, definition: ClassDefinition) -> ast.ClassDef | None:
        """
        :param definition: A class.
        :return: Its statement, ``None`` when that stands within another one.
        """
        for node in self.code.reader.sources[definition.file].tree.body:
            if (
                isinstance(node, ast.ClassDef)
                and node.name == definition.name
                and node.lineno in definition.lines.numbers
            ):
                return node
        return None

    def refusal(self, one: FieldDeclaration) -> MixinRefusal | None:
        """
        :param one: A class declaring the field.
        :return: Why it cannot inherit the mixin, ``None`` when it can.
        """
        if isinstance(self.place, MixinRefusal):
            return self.place
        if self.statement(one.owner) is None:
            return MixinRefusal.NOT_AT_TOP_LEVEL
        if self.repeated.mixin and one.meaning != self.repeated.mixin.meaning:
            return MixinRefusal.OTHER_DOCUMENTATION
        if one.attribute.value is not None:
            return MixinRefusal.DEFAULT
        if self.is_frozen(one.owner) is not self.mixin_is_frozen:
            return MixinRefusal.MIXED_FROZENNESS
        if not self.imports_module(one.owner):
            return MixinRefusal.NOT_IMPORTED
        if "kw_only=True" in self.decorators(one.owner):
            return MixinRefusal.KEYWORDS_ONLY
        below = self.code.hierarchy.subclasses.get(one.owner.place, ())
        mixin = self.repeated.mixin and self.repeated.mixin.owner
        if mixin and any(
            mixin in self.code.hierarchy.lineage(each).classes for each in below
        ):
            return MixinRefusal.MIXIN_IN_SUBCLASS
        return self.refusal_of_order(one)

    def refusal_of_order(self, one: FieldDeclaration) -> MixinRefusal | None:
        """
        :param one: A class declaring the field.
        :return: What the field's new place among the class's fields would break.
        """
        own = list(self.code.hierarchy.own_fields(one.owner))
        inherited = {
            attribute.name
            for base in self.code.hierarchy.lineage(one.owner).classes[1:]
            for attribute in base.attributes
        }
        new_names = [field.name for field in own if field.name not in inherited]
        if new_names[0] == one.attribute.name:
            return None
        made = (one.owner, *self.code.hierarchy.subclasses.get(one.owner.place, ()))
        if any(self.construction_calls.get(each.place) for each in made):
            return MixinRefusal.POSITIONAL_CONSTRUCTION
        if any(each.name in self.matched_by_position for each in made):
            return MixinRefusal.MATCHED_BY_POSITION
        if self.code.hierarchy.is_validated_model(one.owner):
            return MixinRefusal.WRITTEN_ORDER
        if any("order=True" in self.decorators(each) for each in made):
            return MixinRefusal.COMPARED_IN_ORDER
        return None

    def decorators(self, definition: ClassDefinition) -> str:
        """
        :param definition: A class.
        :return: What is written above it.
        """
        return "\n".join(self.code.lines(definition)).partition("\nclass ")[0]

    def is_frozen(self, definition: ClassDefinition) -> bool:
        """
        :param definition: A dataclass.
        :return: Whether its instances refuse assignment.
        """
        options = definition.dataclass_options
        return self.code.hierarchy.is_validated_model(definition) or (
            options is not None and options.is_frozen is StaticTruth.YES
        )

    @cached_property
    def mixin_is_frozen(self) -> bool:
        """
        Whether the mixin is frozen: as the existing one is, or as most classes are.
        """
        if self.repeated.mixin is not None:
            return self.is_frozen(self.repeated.mixin.owner)
        frozen = [self.is_frozen(one.owner) for one in self.repeated.declarations]
        return 2 * sum(frozen) >= len(frozen)

    def imports_module(self, definition: ClassDefinition) -> bool:
        """
        :param definition: A class declaring the field.
        :return: Whether its file is the mixin's, or imports from it whenever it runs.
        """
        if definition.file == self.place.file:
            return True
        module = self.code.by_place[DefinitionPlace(definition.module, definition.file)]
        only_for_types = (
            "TYPE_CHECKING" in self.code.reader.sources[definition.file].text
        )
        return (
            isinstance(module, ModuleDefinition)
            and not only_for_types
            and any(
                one.reference.place is not None
                and one.reference.place.file == self.place.file
                for one in module.imports
            )
        )


# %% writing the change


@dataclass(frozen=True)
class MixinWriter:
    """
    Writes one mixin and the classes that inherit it.
    """

    extraction: FieldExtraction
    """
    The field moved.
    """

    fitting: tuple[FieldDeclaration, ...]
    """
    The classes that inherit it from now on.
    """

    def source(self, file: PurePosixPath) -> SourceText:
        """
        :param file: A file of the commit.
        :return: Its text.
        """
        text = self.extraction.code.reader.sources[file].text
        return SourceText.from_text(file, text)

    def edits(self) -> Iterator[SourceEdit]:
        """
        :return: Every change.
        """
        place = self.extraction.place
        if place.is_new:
            yield from self.new_mixin(place)
        for one in self.fitting:
            yield from self.inheriting(one, place)
        for file in sorted({one.owner.file for one in self.fitting} - {place.file}):
            yield self.importing(file, place)

    def new_mixin(self, place: MixinPlace) -> Iterator[SourceEdit]:
        """
        :param place: The mixin.
        :return: The changes writing it.
        """
        source = self.source(place.file)
        attribute = self.fitting[0].attribute
        declaration = self.lines_of(self.fitting[0].owner.file, attribute)
        words = attribute.name.replace("_", " ")
        frozen = "(frozen=True)" if self.extraction.mixin_is_frozen else ""
        text = (
            f"@dataclass{frozen}\nclass {place.name}:\n"
            f'    """\n    Something that holds its {words}.\n    """\n\n'
            f"{declaration}"
        )
        position = source.line_start(place.before_line)
        yield SourceEdit(place.file, position, position, f"\n\n{text}\n\n")
        text_of_file = self.extraction.code.reader.sources[place.file].text
        if "import dataclass" not in text_of_file:
            yield self.after_first_imports(
                place.file, "from dataclasses import dataclass\n"
            )

    def lines_of(self, file: PurePosixPath, attribute: Attribute) -> str:
        """
        :param file: A file.
        :param attribute: An attribute a class in it declares.
        :return: The lines declaring and documenting it.
        """
        source = self.source(file)
        start = source.line_start(attribute.lines.first)
        end = source.line_start(attribute.lines.last + 1)
        return source.content[start:end].decode()

    def importing(self, file: PurePosixPath, place: MixinPlace) -> SourceEdit:
        """
        :param file: A file.
        :param place: The mixin.
        :return: The mixin's name added to what the file imports from its module.
        """
        source = self.source(file)
        for node in self.extraction.code.reader.sources[file].tree.body:
            if (
                isinstance(node, ast.ImportFrom)
                and node.module == place.module
                and not node.level
            ):
                first = node.names[0]
                position = source.offset(first.lineno, first.col_offset)
                return SourceEdit(file, position, position, f"{place.name}, ")
        line = f"from {place.module} import {place.name}\n"
        return self.after_first_imports(file, line)

    def after_first_imports(self, file: PurePosixPath, line: str) -> SourceEdit:
        """
        :param file: A file.
        :param line: An import statement.
        :return: The statement written after the file's first one, that of
            ``annotations``.
        """
        source = self.source(file)
        tree = self.extraction.code.reader.sources[file].tree
        first = next(
            node for node in tree.body if isinstance(node, ast.Import | ast.ImportFrom)
        )
        position = source.line_start(first.end_lineno + 1)
        return SourceEdit(file, position, position, line)

    def inheriting(
        self, one: FieldDeclaration, place: MixinPlace
    ) -> Iterator[SourceEdit]:
        """
        :param one: A class declaring the field.
        :param place: The mixin.
        :return: The changes making the class inherit it instead.
        """
        file = one.owner.file
        source = self.source(file)
        node = self.extraction.statement(one.owner)
        arguments = [*node.bases, *(keyword.value for keyword in node.keywords)]
        name_start = source.offset(node.lineno, node.col_offset) + len("class ")
        header_end = source.content.index(b":\n", name_start)
        if node.bases:
            first = node.bases[0]
            position = source.offset(first.lineno, first.col_offset)
            yield SourceEdit(file, position, position, f"{place.name}, ")
        elif arguments:
            position = source.content.index(b"(", name_start) + 1
            yield SourceEdit(file, position, position, f"{place.name}, ")
        else:
            yield SourceEdit(file, header_end, header_end, f"({place.name})")
        start = source.line_start(one.attribute.lines.first)
        end = source.line_start(one.attribute.lines.last + 1)
        is_whole_body = (
            node.body[0].lineno >= one.attribute.lines.first
            and node.end_lineno == one.attribute.lines.last
        )
        yield SourceEdit(file, start, end, "    pass\n" if is_whole_body else "")


# %% the fixer


@dataclass(frozen=True)
class FieldMixinFixer:
    """
    Moves each repeated field into a mixin where nothing but the place of the field
    among its class's changes, and lists every class where more would.
    """

    def plan(self, code: RepositoryCode) -> FixPlan:
        """
        :param code: A repository.
        :return: The changes to its commit.
        """
        rule = RepeatedFieldRule()
        calls = self.construction_calls(code)
        matched = self.matched_by_position(code)
        changed: set[DefinitionPlace] = set()
        edits: list[SourceEdit] = []
        refusals: list[Refusal] = []
        fixed: list[HitPlace] = []
        for repeated in rule.found_in_python(rule.records(code)):
            extraction = FieldExtraction(code, repeated, calls, matched)
            reasons = {
                one.owner.place: MixinRefusal.ANOTHER_MIXIN
                if one.owner.place in changed
                else extraction.refusal(one)
                for one in repeated.declarations
            }
            fitting = tuple(
                one for one in repeated.declarations if reasons[one.owner.place] is None
            )
            if len(fitting) < 2 and repeated.mixin is None:
                fitting = ()
            for one in repeated.declarations:
                place = HitPlace(
                    one.owner.file,
                    one.attribute.lines,
                    f"{one.owner.qualified_name}.{one.attribute.name}",
                )
                if one in fitting:
                    fixed.append(place)
                    changed.add(one.owner.place)
                    continue
                reason = reasons[one.owner.place] or MixinRefusal.ALONE
                refusals.append(Refusal(place, reason))
            if fitting:
                edits.extend(MixinWriter(extraction, fitting).edits())
        return FixPlan(tuple(edits), tuple(refusals), tuple(fixed))

    @staticmethod
    def matched_by_position(code: RepositoryCode) -> frozenset[str]:
        """
        :param code: A repository.
        :return: The last names of the classes whose fields a pattern matches by
            position.
        """
        return frozenset(
            ast.unparse(node.cls).rpartition(".")[2]
            for module in code.reader.sources.values()
            for node in ast.walk(module.tree)
            if isinstance(node, ast.MatchClass) and node.patterns
        )

    @staticmethod
    def construction_calls(
        code: RepositoryCode,
    ) -> Mapping[DefinitionPlace, tuple[CallSite, ...]]:
        """
        :param code: A repository.
        :return: The calls making an instance of each class with an argument passed by
            position, a call on a method's own class among them.
        """
        calls: dict[DefinitionPlace, tuple[CallSite, ...]] = {}
        for call in CallReader(code, fewest_arguments=1).calls():
            made: list[DefinitionPlace] = []
            if isinstance(call.callee, ClassDefinition):
                made.append(call.callee.place)
            elif call.gap is ResolutionGap.UNKNOWN_CALLEE and ast.unparse(
                call.node.func
            ) in ("cls", "type(self)", "self.__class__"):
                made.append(DefinitionPlace(call.caller.rpartition(".")[0], call.file))
            elif ast.unparse(call.node.func).rpartition(".")[
                2
            ] in CALLS_APPLYING_A_CLASS and isinstance(call.node.args[0], ast.Name):
                made.extend(
                    place
                    for place, definition in code.hierarchy.by_place.items()
                    if definition.name == call.node.args[0].id
                )
            for place in made:
                calls[place] = (*calls.get(place, ()), call)
        return calls
