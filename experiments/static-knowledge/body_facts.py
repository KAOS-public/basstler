"""
Reads the facts a function's body states, with every receiver's type resolved by mypy, and
writes them as one JSON file. Nothing of the repository read is imported or run.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from mypy import build, nodes
from mypy.modulefinder import BuildSource
from mypy.options import Options
from mypy.traverser import TraverserVisitor
from mypy.types import (
    AnyType,
    CallableType,
    Instance,
    LiteralType,
    Overloaded,
    ProperType,
    TupleType,
    Type,
    TypedDictType,
    TypeType,
    TypeVarType,
    UnionType,
    get_proper_type,
)

# %% the kinds of facts


class FactKind(StrEnum):
    """
    What a body does with the definition or name a fact points at.
    """

    CALLS = "calls"
    """
    Calls a function, method, property or operator method.
    """

    CONSTRUCTS = "constructs"
    """
    Builds an instance of a class; the detail lists the arguments given.
    """

    MENTIONS = "mentions"
    """
    Names a function or class without calling it there, as when it is passed on.
    """

    READS_FIELD = "reads field"
    """
    Reads an attribute that is stored, of a known class.
    """

    WRITES_FIELD = "writes field"
    """
    Assigns an attribute of a known class.
    """

    READS_MODULE_VALUE = "reads module value"
    """
    Reads a name bound at module level.
    """

    RAISES = "raises"
    """
    Raises an exception class.
    """

    OUTSIDE = "touches outside"
    """
    Calls into a library module that reaches beyond the program.
    """

    UNRESOLVED = "unresolved"
    """
    Uses a member of a value whose type is not known.
    """


OUTSIDE_MODULES = (
    "subprocess",
    "os",
    "pathlib",
    "shutil",
    "socket",
    "urllib",
    "requests",
    "httpx",
    "time",
    "datetime",
    "random",
    "secrets",
    "tempfile",
    "platform",
    "sys",
    "importlib",
    "pkgutil",
    "sqlalchemy",
)
"""
Library modules whose functions read or change something outside the program.
"""

NOT_PYTHON = ("invalid_syntax_module.py",)
"""
Test data that is wrong on purpose and that mypy would stop at.
"""

OPERATOR_METHODS = {
    "==": "__eq__",
    "!=": "__eq__",
    "<": "__lt__",
    ">": "__gt__",
    "<=": "__le__",
    ">=": "__ge__",
    "in": "__contains__",
    "not in": "__contains__",
    "+": "__add__",
    "-": "__sub__",
    "*": "__mul__",
    "/": "__truediv__",
    "//": "__floordiv__",
    "%": "__mod__",
    "&": "__and__",
    "|": "__or__",
    "^": "__xor__",
    "@": "__matmul__",
    "**": "__pow__",
}
"""
The method each operator calls on its left operand.
"""


@dataclass(frozen=True)
class Fact:
    """
    One thing a body does.
    """

    kind: FactKind
    """
    What it does.
    """

    target: str
    """
    The full name of what it does it to.
    """

    line: int
    """
    The line of the source file.
    """

    detail: str = ""
    """
    The arguments given, for a call or construction.
    """


# %% reading one module


@dataclass
class BodyReader(TraverserVisitor):
    """
    Collects the facts of every body of one module.
    """

    types: dict[nodes.Expression, Type]
    """
    The type mypy gave each expression.
    """

    prefix: str
    """
    The name of the module read.
    """

    facts: dict[str, set[Fact]] = field(default_factory=lambda: defaultdict(set))
    """
    The facts found, by the full name of the scope whose body states them.
    """

    parameters: dict[str, list[str]] = field(default_factory=dict)
    """
    The parameter names of every function.
    """

    scopes: list[str] = field(default_factory=list)
    """
    The names of the scopes the reader is inside of, outermost first.
    """

    assigned: set[int] = field(default_factory=set)
    """
    The identities of the member expressions that are assigned to.
    """

    def __post_init__(self) -> None:
        """
        Prepare the visitor mypy implements.
        """
        super().__init__()

    @property
    def scope(self) -> str:
        """
        The full name of the scope being read.
        """
        return ".".join([self.prefix, *self.scopes])

    def add(
        self, kind: FactKind, target: str, node: nodes.Context, detail: str = ""
    ) -> None:
        """
        Record a fact of the scope being read.
        """
        self.facts[self.scope].add(Fact(kind, target, node.line, detail))

    # %% scopes

    def visit_func_def(self, o: nodes.FuncDef) -> None:
        """
        Read a function in a scope of its own; its defaults belong to the scope around it.
        """
        for argument in o.arguments:
            if argument.initializer is not None:
                argument.initializer.accept(self)
        self.scopes.append(o.name)
        self.parameters[self.scope] = [
            argument.variable.name for argument in o.arguments
        ]
        o.body.accept(self)
        self.scopes.pop()

    def visit_class_def(self, o: nodes.ClassDef) -> None:
        """
        Read a class body in a scope of its own.
        """
        for decorator in o.decorators:
            decorator.accept(self)
        self.scopes.append(o.name)
        o.defs.accept(self)
        self.scopes.pop()

    # %% resolving

    def owners(self, expression: nodes.Expression) -> Iterator[nodes.TypeInfo | None]:
        """
        The classes a value may be an instance of, ``None`` for one not known.
        """
        found = self.types.get(expression)
        if found is None:
            yield None
            return
        yield from self.owners_of_type(get_proper_type(found))

    def owners_of_type(self, found: ProperType) -> Iterator[nodes.TypeInfo | None]:
        """
        The classes a type stands for.
        """
        match found:
            case Instance():
                yield found.type
            case TypeType():
                yield from self.owners_of_type(found.item)
            case UnionType():
                for item in found.items:
                    yield from self.owners_of_type(get_proper_type(item))
            case TypeVarType():
                yield from self.owners_of_type(get_proper_type(found.upper_bound))
            case CallableType() if found.is_type_obj():
                yield found.type_object()
            case Overloaded() if found.is_type_obj():
                yield found.type_object()
            case AnyType():
                yield None
            case TupleType():
                yield found.partial_fallback.type
            case CallableType() | LiteralType() | TypedDictType():
                yield found.fallback.type
            case Overloaded():
                yield found.fallback.type

    def member(self, owner: nodes.TypeInfo, name: str) -> tuple[str, bool]:
        """
        The full name of a class's member, looked up through its bases, and whether using
        it runs code.
        """
        symbol = owner.get(name)
        if symbol is None or symbol.node is None:
            return f"{owner.fullname}.{name}", False
        node = symbol.node
        holder = next(
            (base.fullname for base in owner.mro if name in base.names), owner.fullname
        )
        runs = isinstance(
            node, nodes.FuncDef | nodes.OverloadedFuncDef | nodes.Decorator
        )
        return f"{holder}.{name}", runs

    def use_member(
        self,
        expression: nodes.Expression,
        name: str,
        node: nodes.Context,
        detail: str = "",
    ) -> None:
        """
        Record the use of a member of a value.
        """
        for owner in self.owners(expression):
            if owner is None:
                self.add(FactKind.UNRESOLVED, name, node, detail)
                continue
            target, runs = self.member(owner, name)
            if runs:
                self.add(FactKind.CALLS, target, node, detail)
            elif id(node) in self.assigned:
                self.add(FactKind.WRITES_FIELD, target, node)
            else:
                self.add(FactKind.READS_FIELD, target, node)
            self.note_outside(target, node)

    def note_outside(self, target: str, node: nodes.Context) -> None:
        """
        Record a use of a library module that reaches outside the program.
        """
        if target.partition(".")[0] in OUTSIDE_MODULES:
            self.add(FactKind.OUTSIDE, target, node)

    # %% expressions

    def arguments(self, call: nodes.CallExpr) -> str:
        """
        How a call gives its arguments: the count of positional ones and the names.
        """
        given = []
        for kind, name in zip(call.arg_kinds, call.arg_names, strict=True):
            given.append(
                name or {nodes.ARG_STAR: "*", nodes.ARG_STAR2: "**"}.get(kind, "_")
            )
        return ", ".join(given)

    def visit_call_expr(self, o: nodes.CallExpr) -> None:
        """
        Record a call or a construction, then what its arguments do.
        """
        callee = o.callee
        while isinstance(callee, nodes.IndexExpr):
            callee = callee.base
        detail = self.arguments(o)
        if isinstance(callee, nodes.MemberExpr) and not callee.fullname:
            self.use_member(callee.expr, callee.name, callee, detail)
            callee.expr.accept(self)
        elif isinstance(callee, nodes.RefExpr):
            self.use_name(callee, detail, is_called=True)
            if isinstance(callee, nodes.MemberExpr):
                callee.expr.accept(self)
        else:
            callee.accept(self)
        for argument in o.args:
            argument.accept(self)

    def use_name(
        self, o: nodes.RefExpr, detail: str = "", is_called: bool = False
    ) -> None:
        """
        Record what a resolved name stands for.
        """
        node = o.node
        name = o.fullname
        if isinstance(node, nodes.TypeInfo):
            kind = FactKind.CONSTRUCTS if is_called else FactKind.MENTIONS
            self.add(kind, node.fullname, o, detail)
        elif isinstance(
            node, nodes.FuncDef | nodes.OverloadedFuncDef | nodes.Decorator
        ):
            self.add(
                FactKind.CALLS if is_called else FactKind.MENTIONS, name, o, detail
            )
        elif isinstance(node, nodes.Var) and o.kind == nodes.GDEF:
            self.add(FactKind.READS_MODULE_VALUE, name, o)
        elif is_called and isinstance(node, nodes.Var):
            for owner in self.owners(o):
                if owner is None:
                    self.add(FactKind.UNRESOLVED, o.name, o, detail)
                else:
                    self.add(FactKind.CONSTRUCTS, owner.fullname, o, detail)
        if name:
            self.note_outside(name, o)

    def visit_name_expr(self, o: nodes.NameExpr) -> None:
        """
        Record the use of a name.
        """
        self.use_name(o)

    def visit_member_expr(self, o: nodes.MemberExpr) -> None:
        """
        Record the use of an attribute, and what the value before it does.
        """
        if o.fullname and o.node is not None:
            self.use_name(o)
        else:
            self.use_member(o.expr, o.name, o)
        o.expr.accept(self)

    def visit_super_expr(self, o: nodes.SuperExpr) -> None:
        """
        Record a call of the next implementation in the bases.
        """
        if o.info is None:
            return
        for base in o.info.mro[1:]:
            if o.name in base.names:
                self.add(FactKind.CALLS, f"{base.fullname}.{o.name}", o)
                return

    def visit_op_expr(self, o: nodes.OpExpr) -> None:
        """
        Record the method an operator calls.
        """
        self.use_operator(o.left, o.op, o)
        super().visit_op_expr(o)

    def visit_comparison_expr(self, o: nodes.ComparisonExpr) -> None:
        """
        Record the methods the comparisons call.
        """
        for left, operator, right in zip(
            o.operands, o.operators, o.operands[1:], strict=False
        ):
            self.use_operator(right if "in" in operator else left, operator, o)
        super().visit_comparison_expr(o)

    def use_operator(
        self, operand: nodes.Expression, operator: str, node: nodes.Context
    ) -> None:
        """
        Record the call an operator makes on an operand.
        """
        if operator in OPERATOR_METHODS:
            self.use_implicit(operand, OPERATOR_METHODS[operator], node)

    def use_implicit(
        self, operand: nodes.Expression, name: str, node: nodes.Context
    ) -> None:
        """
        Record a method the language calls on a value, where its class defines one.
        """
        for owner in self.owners(operand):
            if owner is not None and owner.get(name) is not None:
                self.add(FactKind.CALLS, self.member(owner, name)[0], node)

    def visit_index_expr(self, o: nodes.IndexExpr) -> None:
        """
        Record the call an index makes.
        """
        self.use_implicit(o.base, "__getitem__", o)
        super().visit_index_expr(o)

    def visit_for_stmt(self, o: nodes.ForStmt) -> None:
        """
        Record the call a loop makes.
        """
        self.use_implicit(o.expr, "__iter__", o)
        super().visit_for_stmt(o)

    def visit_generator_expr(self, o: nodes.GeneratorExpr) -> None:
        """
        Record the calls a comprehension makes.
        """
        for sequence in o.sequences:
            self.use_implicit(sequence, "__iter__", o)
        super().visit_generator_expr(o)

    def visit_with_stmt(self, o: nodes.WithStmt) -> None:
        """
        Record the calls a ``with`` makes.
        """
        for expression in o.expr:
            self.use_implicit(expression, "__enter__", o)
            self.use_implicit(expression, "__exit__", o)
        super().visit_with_stmt(o)

    # %% statements

    def visit_assignment_stmt(self, o: nodes.AssignmentStmt) -> None:
        """
        Remember which attributes are assigned.
        """
        for value in o.lvalues:
            if isinstance(value, nodes.MemberExpr):
                self.assigned.add(id(value))
        super().visit_assignment_stmt(o)

    def visit_raise_stmt(self, o: nodes.RaiseStmt) -> None:
        """
        Record the exception raised.
        """
        raised = o.expr.callee if isinstance(o.expr, nodes.CallExpr) else o.expr
        if isinstance(raised, nodes.RefExpr):
            self.add(FactKind.RAISES, raised.fullname or raised.name, o)
        super().visit_raise_stmt(o)


# %% reading a repository


@dataclass(frozen=True)
class SourceTree:
    """
    One directory of modules and the prefix its modules are named with.
    """

    root: Path
    """
    The directory the module names start at.
    """

    prefix: str = ""
    """
    What is put before every module name, for test folders that share names.
    """

    def sources(self, folder: Path) -> Iterator[BuildSource]:
        """
        Every module below a folder.
        """
        for path in sorted(folder.rglob("*.py")):
            parts = path.relative_to(self.root).with_suffix("").parts
            if not all(part.isidentifier() for part in parts):
                continue
            if path.name in NOT_PYTHON:
                continue
            if parts[-1] == "__init__":
                parts = parts[:-1]
            if parts:
                yield BuildSource(
                    str(path), ".".join((*filter(None, [self.prefix]), *parts))
                )


def basstler_sources(root: Path) -> Iterator[BuildSource]:
    """
    Every module of basstler's distributions, their tests and the shared test support.
    """
    for package in sorted((root / "packages").iterdir()):
        yield from SourceTree(package / "src").sources(package / "src")
        prefix = f"tests_{package.name.replace('-', '_')}"
        yield from SourceTree(package / "tests", prefix).sources(package / "tests")
    support = root / "test_support"
    yield from SourceTree(support).sources(support / "basstler_testing")


def krrood_sources(root: Path) -> Iterator[BuildSource]:
    """
    Every module of krrood's distributions and tests.
    """
    for source in sorted(root.glob("krrood/*/src")):
        yield from SourceTree(source).sources(source)
    yield from SourceTree(root).sources(root / "test" / "krrood_test")


def read(
    sources: list[BuildSource], python: Path | None, search: list[str]
) -> dict[str, object]:
    """
    The facts of every module, with the class hierarchy they are resolved in.

    :param python: An interpreter whose libraries are read too, ``None`` to leave every
        value of a library class unknown.
    """
    options = Options()
    options.python_executable = python and str(python)
    options.export_types = True
    options.preserve_asts = True
    options.check_untyped_defs = True
    options.incremental = False
    options.ignore_missing_imports = True
    options.follow_imports = "silent"
    options.namespace_packages = True
    options.explicit_package_bases = True
    options.mypy_path = search
    result = build.build(sources, options)
    wanted = {source.module: source.path for source in sources}
    facts: dict[str, list[dict[str, object]]] = {}
    parameters: dict[str, list[str]] = {}
    classes: dict[str, dict[str, object]] = {}
    for module in wanted:
        tree = result.files.get(module)
        if tree is None:
            continue
        reader = BodyReader(types=result.types, prefix=module)
        tree.accept(reader)
        parameters |= reader.parameters
        for scope, found in reader.facts.items():
            facts[scope] = [
                {
                    "kind": fact.kind,
                    "target": fact.target,
                    "line": fact.line,
                    "detail": fact.detail,
                }
                for fact in sorted(
                    found, key=lambda fact: (fact.line, fact.kind, fact.target)
                )
            ]
        for name, node, _ in tree.local_definitions():
            if isinstance(node.node, nodes.TypeInfo):
                info = node.node
                classes[info.fullname] = {
                    "bases": [base.fullname for base in info.mro[1:]],
                    "members": sorted(info.names),
                    "abstract": [name for name, _ in info.abstract_attributes],
                }
    return {
        "modules": wanted,
        "facts": facts,
        "parameters": parameters,
        "classes": classes,
        "errors": len(result.errors),
    }


def main() -> None:
    """
    Write the facts of one repository.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", choices=("basstler", "krrood"))
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--python", type=Path, help="reads its libraries too")
    options = parser.parse_args()
    root = options.root.resolve()
    if options.repository == "basstler":
        sources = list(basstler_sources(root))
        search = [
            *map(str, sorted(root.glob("packages/*/src"))),
            str(root / "test_support"),
        ]
    else:
        sources = list(krrood_sources(root))
        search = [*map(str, sorted(root.glob("krrood/*/src"))), str(root)]
    content = read(sources, options.python, search)
    options.output.write_text(json.dumps(content), encoding="utf-8")
    facts = content["facts"]
    print(
        len(sources),
        "modules,",
        len(facts),
        "scopes,",
        sum(map(len, facts.values())),
        "facts",
    )


if __name__ == "__main__":
    main()
