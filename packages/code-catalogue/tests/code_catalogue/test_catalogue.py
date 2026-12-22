"""
Tests for the catalogue of a commit's definitions.
"""

from __future__ import annotations

import ast
import gc
from pathlib import PurePosixPath

import pytest

from basstler.code_catalogue.catalogue import (
    PausedGarbageCollection,
    UnreadableFile,
    UnreadableFileReason,
)
from basstler.code_catalogue.definitions import (
    AttributePlace,
    ClassDefinition,
    DataclassFieldOptions,
    DataclassOptions,
    DefinitionKind,
    FunctionDefinition,
    ModuleDefinition,
    ParameterKind,
    StaticTruth,
)
from basstler.code_catalogue.reader import DefinitionReader
from basstler.code_catalogue.references import (
    Annotation,
    Basis,
    DerivedReference,
    MissingAnnotation,
    UnknownReason,
    UnknownReference,
)
from basstler.code_catalogue.syntax_hash import NormalisedCode
from basstler.text_file import TextFile

from basstler_testing.constants.paths import CodeCatalogueSample

from basstler_testing.code_catalogue_sample import SampleFile

from .samples import CatalogueLookup

# %% which definitions


def test_every_definition_is_listed_as_written_after_its_module(base: CatalogueLookup):
    """
    A file's module comes first, then each definition at any depth, by kind and
    qualified name.
    """
    listed = [
        (definition.kind, definition.qualified_name, definition.occurrence)
        for definition in base.catalogue.definitions
        if definition.file == SampleFile.AREAS.path
    ]
    assert listed == [
        (DefinitionKind.MODULE, "shapes.areas", 1),
        (DefinitionKind.MODULE_VALUE, "shapes.areas.Corners", 1),
        (DefinitionKind.CLASS, "shapes.areas.Corner", 1),
        (DefinitionKind.CLASS, "shapes.areas.Shape", 1),
        (DefinitionKind.METHOD, "shapes.areas.Shape.area", 1),
        (DefinitionKind.METHOD, "shapes.areas.Shape.grown", 1),
        (DefinitionKind.CLASS, "shapes.areas.Polygon", 1),
        (DefinitionKind.METHOD, "shapes.areas.Polygon.__post_init__", 1),
        (DefinitionKind.METHOD, "shapes.areas.Polygon.area", 1),
        (DefinitionKind.CLASS, "shapes.areas.Square", 1),
        (DefinitionKind.METHOD, "shapes.areas.Square.owner", 1),
        (DefinitionKind.METHOD, "shapes.areas.Square.owner", 2),
        (DefinitionKind.FUNCTION, "shapes.areas.identity", 1),
        (DefinitionKind.FUNCTION, "shapes.areas.largest", 1),
        (DefinitionKind.TYPE_PARAMETER, "shapes.areas.largest.S", 1),
        (DefinitionKind.FUNCTION, "shapes.areas.largest.<locals>.area_of", 1),
    ]


def test_a_file_that_does_not_parse_is_named_as_unreadable(base: CatalogueLookup):
    """
    Its definitions are missing, and the catalogue says which file and why.
    """
    assert base.catalogue.unreadable_files == (
        UnreadableFile(SampleFile.UNPARSABLE.path, UnreadableFileReason.NOT_PYTHON),
    )


@pytest.mark.parametrize(
    ("qualified_name", "import_root", "name_basis"),
    [
        ("shapes", PurePosixPath("src"), Basis.DERIVED),
        ("shapes.areas", PurePosixPath("src"), Basis.DERIVED),
        ("report", None, Basis.UNKNOWN),
    ],
)
def test_a_module_says_whether_a_project_file_decides_its_path(
    base: CatalogueLookup,
    qualified_name: str,
    import_root: PurePosixPath | None,
    name_basis: Basis,
):
    """
    A module under a declared import root is known by the path it is imported by; a
    script outside one only by its own name.
    """
    module = base.one(qualified_name)
    assert isinstance(module, ModuleDefinition)
    assert (module.import_root, module.name_basis) == (import_root, name_basis)


def test_the_lines_of_a_definition_hold_its_decorators_and_a_value_its_documentation(
    base: CatalogueLookup,
):
    """
    The source found at the lines starts with the first decorator, or ends with the
    string documenting the value.
    """
    source = TextFile(CodeCatalogueSample.BASE_TREE / SampleFile.AREAS).read()
    decorated, documented = (
        source.splitlines()[lines.first - 1 : lines.last]
        for lines in (
            base.one("shapes.areas.Corner").lines,
            base.one("shapes.areas.Corners").lines,
        )
    )
    assert decorated[0] == "@dataclass(frozen=True)"
    assert documented == [
        'Corners = tuple["Corner", ...]',
        '"""',
        "The corners of a figure.",
        '"""',
    ]


def test_a_definition_in_a_block_that_may_not_run_is_conditional():
    """
    A definition under an ``if`` is; what it holds, and one beside it, is not.
    """
    definitions = DefinitionReader.for_file_alone(
        TextFile(CodeCatalogueSample.CONDITIONAL).read(), PurePosixPath("fallback.py")
    ).definitions()
    assert {one.qualified_name: one.is_conditional for one in definitions} == {
        "fallback": False,
        "fallback.has_colour": False,
        "fallback.Painter": True,
        "fallback.Painter.paint": False,
    }


def test_a_parameter_an_attribute_an_import_and_a_docstring_each_have_lines(
    base: CatalogueLookup,
):
    """
    The source found at the lines is that part and nothing else on other lines.
    """
    module = base.one("shapes.areas")
    corner = base.one("shapes.areas.Corner")
    assert isinstance(module, ModuleDefinition)
    source = TextFile(CodeCatalogueSample.BASE_TREE / SampleFile.AREAS).read()
    parts = {
        "parameter": base.parameters("shapes.areas.identity")[0].lines,
        "attribute": base.attribute("shapes.areas.Polygon", "colour").lines,
        "import": next(
            name.lines for name in module.imports if name.bound_name == "Conflicted"
        ),
        "docstring": corner.docstring_lines,
    }
    assert {
        part: [
            line.strip() for line in source.splitlines()[lines.first - 1 : lines.last]
        ]
        for part, lines in parts.items()
    } == {
        "parameter": ["def identity(value: Corner) -> Corner:"],
        "attribute": [
            "colour: Colour = Colour.RED",
            '"""',
            "What it is filled with.",
            '"""',
        ],
        "import": ["from shapes.unparsable import Conflicted"],
        "docstring": ['"""', "A point where two sides meet.", '"""'],
    }


# %% signatures


def test_a_signature_lists_each_parameter_with_how_it_is_passed(base: CatalogueLookup):
    """
    Every parameter keeps its kind, default and whether it takes the instance.
    """
    assert [
        (parameter.name, parameter.kind, parameter.default, parameter.is_receiver)
        for parameter in base.parameters("shapes.areas.Shape.grown")
    ] == [
        ("self", ParameterKind.POSITIONAL_ONLY, None, True),
        ("factor", ParameterKind.POSITIONAL_ONLY, None, False),
        ("offsets", ParameterKind.REMAINING_POSITIONAL, None, False),
        ("about", ParameterKind.KEYWORD_ONLY, "None", False),
    ]


def test_an_annotation_names_the_types_in_it_and_a_missing_one_is_unknown(
    base: CatalogueLookup,
):
    """
    Each side of a union is followed to its definition; an unannotated parameter's type
    is unknown.
    """
    _, _, offsets, about = base.parameters("shapes.areas.Shape.grown")
    assert offsets.declared_type == MissingAnnotation()
    assert about.declared_type == Annotation(
        "Corner | None",
        (
            DerivedReference(
                "Corner", "Corner", "shapes.areas.Corner", SampleFile.AREAS.path
            ),
        ),
    )


def test_a_type_parameter_is_what_its_name_refers_to(base: CatalogueLookup):
    """
    An annotation naming a type parameter refers to that parameter, within the function
    declaring it as well as in one it holds.
    """
    parameter = base.one("shapes.areas.largest.S")
    (shapes, _) = base.parameters("shapes.areas.largest")
    (shape,) = base.parameters("shapes.areas.largest.<locals>.area_of")
    for declared_type in (shapes.declared_type, shape.declared_type):
        assert declared_type.references == (
            DerivedReference("S", "S", parameter.qualified_name, parameter.file),
        )


# %% classes


def test_a_dataclass_records_its_options_and_how_its_initializer_takes_each_field(
    base: CatalogueLookup,
):
    """
    A field configured out of the initializer and a class variable are told from the
    fields it takes.
    """
    polygon = base.one("shapes.areas.Polygon")
    assert isinstance(polygon, ClassDefinition)
    assert polygon.dataclass_options == DataclassOptions(
        is_frozen=StaticTruth.NO,
        is_keyword_only=StaticTruth.YES,
        generates_initializer=StaticTruth.YES,
    )
    assert {
        attribute.name: attribute.dataclass_field
        for attribute in polygon.attributes
        if attribute.name in ("corners", "fill", "known")
    } == {
        "corners": DataclassFieldOptions(StaticTruth.YES, StaticTruth.YES),
        "fill": DataclassFieldOptions(StaticTruth.NO, StaticTruth.YES),
        "known": None,
    }


def test_an_attribute_keeps_its_documentation_and_value(base: CatalogueLookup):
    """
    The string below an attribute documents it.
    """
    colour = base.attribute("shapes.areas.Polygon", "colour")
    assert (colour.docstring, colour.value) == (
        "What it is filled with.",
        "Colour.RED",
    )


def test_attributes_a_method_assigns_on_the_instance_are_listed(base: CatalogueLookup):
    """
    An annotated one has its type; one without annotation is listed with an unknown
    type.
    """
    cached_area = base.attribute("shapes.areas.Polygon", "cached_area")
    label = base.attribute("shapes.areas.Polygon", "label")
    assert cached_area.place is label.place is AttributePlace.METHOD_BODY
    assert cached_area.declared_type == Annotation(
        "float", (DerivedReference("float", "float", "builtins.float"),)
    )
    assert label.declared_type == MissingAnnotation()


def test_every_attribute_a_method_assigns_on_its_receiver_is_listed_and_no_other():
    """
    An unpacking, a ``with`` and a loop assign attributes too; a static method has no
    receiver, and one assigned another object is none any more.

    An attribute the class body leaves without a type has the one a method gives it.
    """
    definitions = DefinitionReader.for_file_alone(
        TextFile(CodeCatalogueSample.RECEIVER_ATTRIBUTES).read(),
        PurePosixPath("module.py"),
    ).definitions()
    (node,) = [one for one in definitions if isinstance(one, ClassDefinition)]
    assert {
        attribute.name: (attribute.place, attribute.declared_type.text)
        for attribute in node.attributes
    } == {
        "late": (AttributePlace.CLASS_BODY, "int"),
        "annotated": (AttributePlace.CLASS_BODY, "int"),
        **dict.fromkeys(
            (
                "in_conditional_method",
                "first",
                "second",
                "rest",
                "shared",
                "also_shared",
                "opened",
                "looped",
                "on_class",
            ),
            (AttributePlace.METHOD_BODY, None),
        ),
    }


def test_what_literal_and_annotated_list_is_no_type(base: CatalogueLookup):
    """
    The values of ``Literal`` and the metadata of ``Annotated`` are left out.
    """
    assert {
        name: [
            reference.qualified_name
            for reference in base.attribute(
                "shapes.areas.Polygon", name
            ).declared_type.references
        ]
        for name in ("side", "weights")
    } == {
        "side": ["typing.Literal"],
        "weights": ["typing.Annotated", "numpy.ndarray"],
    }


# %% references


@pytest.mark.parametrize(
    ("text", "referred_to", "file"),
    [
        ("shapes.Shape", "shapes.areas.Shape", SampleFile.AREAS),
        ("shapes.areas.Corner", "shapes.areas.Corner", SampleFile.AREAS),
    ],
)
def test_a_name_reexported_by_a_package_refers_to_its_definition(
    base: CatalogueLookup, text: str, referred_to: str, file: SampleFile
):
    """
    A dotted name read through a package is followed to where it is defined.
    """
    references = base.one("report.Titled").references
    assert next(
        reference for reference in references if reference.text == text
    ) == DerivedReference(text, referred_to.rpartition(".")[2], referred_to, file.path)


def test_a_reference_the_source_does_not_decide_says_why(base: CatalogueLookup):
    """
    A module the commit lacks, one that does not parse, an attribute of a property and a
    computed base are all unknown, each for its own reason.
    """
    getter, setter = base.every("shapes.areas.Square.owner")
    assert isinstance(getter, FunctionDefinition)
    assert isinstance(setter, FunctionDefinition)
    computed_base = base.one("report.Titled").references[1]
    assert {
        reference.text: (reference.basis, reference.reason)
        for reference in (
            *getter.signature.returned_type.references,
            *setter.decorators,
            computed_base,
        )
        if isinstance(reference, UnknownReference)
    } == {
        "Absent": (Basis.UNKNOWN, UnknownReason.MODULE_NOT_FOUND),
        "Conflicted": (Basis.UNKNOWN, UnknownReason.UNREADABLE_MODULE),
        "owner.setter": (Basis.UNKNOWN, UnknownReason.ATTRIBUTE_OF_VALUE),
        "namedtuple('Titles', 'title')": (Basis.UNKNOWN, UnknownReason.NOT_A_NAME),
    }


def test_an_annotation_written_as_a_string_is_read_as_the_types_it_names():
    """
    A string that is an expression names its types; one that is none is unknown.
    """
    file = PurePosixPath("quoted.py")
    _, tree = DefinitionReader.for_file_alone(
        TextFile(CodeCatalogueSample.QUOTED).read(), file
    ).definitions()
    assert isinstance(tree, ClassDefinition)
    parent, label = tree.attributes
    assert parent.declared_type.references == (
        DerivedReference("Tree", "Tree", tree.qualified_name, file),
    )
    assert label.declared_type.references == (
        UnknownReference("'not a type'", None, UnknownReason.UNPARSABLE_TEXT),
    )


# %% the hash of a body


@pytest.mark.parametrize(
    ("first", "second", "is_same"),
    [
        ("x = f(1)", "x = f( 1 )  # why", True),
        ("'''old'''\nx = 1", "'''new'''\nx = 1", True),
        ("x = 1", "x = 1\n'''documented'''", True),
        ("x = 1", "x = 2", False),
        ("x = 1", "x = '1'", False),
        ("x = [1, [2]]", "x = [1, 2, []]", False),
        ("x = y.a", "x = y.b", False),
    ],
)
def test_a_hash_changes_only_with_the_code(first: str, second: str, is_same: bool):
    """
    Formatting, comments and documentation leave the hash as it is; any change of the
    code changes it.
    """
    hashes = [
        NormalisedCode.from_nodes(ast.parse(code).body).hash for code in (first, second)
    ]
    assert (hashes[0] == hashes[1]) is is_same


def test_an_empty_piece_python_adds_to_a_formatted_string_does_not_change_its_hash():
    """
    Python 3.12 ends a nested format with an empty string that later versions leave out.
    """
    tree = ast.parse('f"{width:>{height}}"')
    without = NormalisedCode.from_nodes(tree.body).hash
    formatted = next(
        node for node in ast.walk(tree) if isinstance(node, ast.FormattedValue)
    )
    assert isinstance(formatted.format_spec, ast.JoinedStr)
    formatted.format_spec.values.append(ast.Constant(""))
    assert NormalisedCode.from_nodes(tree.body).hash == without


def test_only_an_undecorated_function_returning_its_argument_is_an_identity(
    base: CatalogueLookup,
):
    """
    Its documentation does not matter.
    """
    assert [
        definition.qualified_name
        for definition in base.catalogue.definitions
        if isinstance(definition, FunctionDefinition)
        and definition.returns_its_argument
    ] == ["shapes.areas.identity"]


# %% pausing the search for cycles


@pytest.mark.parametrize("was_enabled", [True, False])
def test_the_search_for_cycles_goes_on_as_before_when_the_work_fails(
    was_enabled: bool, monkeypatch: pytest.MonkeyPatch
):
    """
    It is paused during the work and left as it was found.
    """
    monkeypatch.setattr(gc, "isenabled", lambda: was_enabled)
    calls: list[str] = []
    monkeypatch.setattr(gc, "disable", lambda: calls.append("disable"))
    monkeypatch.setattr(gc, "enable", lambda: calls.append("enable"))
    with pytest.raises(ZeroDivisionError), PausedGarbageCollection():
        _ = 1 / 0
    assert calls == ["disable", "enable"][: 1 + was_enabled]
