"""
Reading each kind of named thing users rely on from one version's files.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath

import yaml

from basstler.class_name import HyphenatedClassName
from basstler.github.release_decision.python_declarations import (
    DeclaredClass,
    ParsedModule,
    PythonDeclarations,
    final_name,
)
from basstler.github.release_decision.surface import (
    PublicSurface,
    SurfaceEntry,
    SurfaceKind,
)
from basstler.github.release_decision.version_files import VersionFiles

FLAG_PREFIX = "--"
"""
What every long option of a command starts with.
"""

PROGRAM = "basstler"
"""
The program every command group is mounted on.
"""

# %% names in the source that carry a meaning


class BaseClassName(StrEnum):
    """
    The classes of basstler whose subclasses are things users rely on.
    """

    COMMAND = "Command"
    """
    A subclass without subclasses is a command.
    """

    ENVIRONMENT_VARIABLE = "EnvironmentVariable"
    """
    Its members' values are the variables' names.
    """

    PLAYBOOK_COMPONENT = "PlaybookComponent"
    """
    Its direct subclasses are what a project's playbook is built from.
    """

    SETUP_STEP = "SetupStep"
    """
    Its subclasses are steps left to the user.
    """

    SETUP_CHECK = "SetupCheck"
    """
    Its subclasses are checks of a checkout's setup.
    """

    CODE_RULE_CHECKER = "CodeRuleChecker"
    """
    Its subclasses check one code rule each.
    """

    MANIFEST_ENTRY = "ManifestEntry"
    """
    Its fields are keys of a plan's manifest.
    """

    POLICY_SECTION = "PolicySection"
    """
    Its fields are keys of the priority policy.
    """


class ConfigurationClassName(StrEnum):
    """
    The enums whose members are the keys of a file users write.
    """

    MANIFEST_KEY = "ManifestKey"
    """
    The keys of a plan's manifest.
    """

    CONFIGURATION_KEY = "ConfigurationKey"
    """
    The keys of the stack's configuration.
    """


class OwnVariablePrefix(StrEnum):
    """
    What the environment variables basstler itself defines start with, as opposed to
    those of the operating system, git or GitHub it also reads.
    """

    BASSTLER = "BASSTLER_"
    """
    The variables of the package and the plugin.
    """

    PERSONAL_NOTES = "CLAUDE_PERSONAL_"
    """
    The variables naming where personal notes are kept.
    """


class CommandDeclaration(StrEnum):
    """
    The names a command is declared through in Python.
    """

    APP = "App"
    """
    Builds a command group.
    """

    COMMAND = "command"
    """
    Decorates a named command of a group.
    """

    DEFAULT = "default"
    """
    Decorates what a group runs without a command's name.
    """

    PARAMETER = "Parameter"
    """
    Renames a command's option.
    """

    ADD_PARSER = "add_parser"
    """
    Declares a named command of a parser.
    """

    ADD_ARGUMENT = "add_argument"
    """
    Declares an option or an argument of a parser.
    """


COMMAND_DECORATORS = (CommandDeclaration.COMMAND, CommandDeclaration.DEFAULT)
"""
What declares a function to be a command.
"""

# %% the reader


class SurfaceReader(ABC):
    """
    Finds the named things of some kinds in one version.
    """

    @abstractmethod
    def read(self, *, files: VersionFiles) -> Iterator[SurfaceEntry]:
        """
        :param files: The version.
        :return: What it finds, in the order of the files.
        """


# %% Python commands


@dataclass(frozen=True, kw_only=True)
class CommandOwner:
    """
    What a command and its flags belong to.
    """

    name: str
    """
    The words invoking it, before the command's own name.
    """

    is_group: bool
    """
    Whether it is a group of the ``basstler`` command, rather than a runnable module.
    """

    @property
    def command_kind(self) -> SurfaceKind:
        """
        What one of its commands is.
        """
        return SurfaceKind.COMMAND if self.is_group else SurfaceKind.MODULE_SUBCOMMAND

    @property
    def flag_kind(self) -> SurfaceKind:
        """
        What an option of one of its commands is.
        """
        return SurfaceKind.FLAG if self.is_group else SurfaceKind.MODULE_FLAG


class CommandReader(SurfaceReader):
    """
    Finds command groups, commands, runnable modules and their flags.
    """

    def read(self, *, files: VersionFiles) -> Iterator[SurfaceEntry]:
        for module in files.python.modules:
            if module.runs_as_script:
                yield SurfaceEntry(
                    kind=SurfaceKind.RUNNABLE_MODULE,
                    label=str(module.module),
                    path=module.path,
                    line_number=1,
                )
            yield from self.groups(module=module, python=files.python)
            yield from self.decorated_commands(module=module, python=files.python)
            yield from self.parser_declarations(module=module, python=files.python)
            yield from self.settings_flags(module=module)
        yield from self.command_classes(python=files.python)

    @staticmethod
    def keyword_text(
        *,
        call: ast.Call,
        keyword: str,
        module: ParsedModule,
        python: PythonDeclarations,
    ) -> str | None:
        """
        :param call: A call.
        :param keyword: The name of one of its keyword arguments.
        :param module: The module calling.
        :param python: What the names in it stand for.
        :return: The text that argument is given, ``None`` when it is not or the text
            cannot be told.
        """
        return next(
            (
                python.text_of(expression=argument.value, module=module)
                for argument in call.keywords
                if argument.arg == keyword
            ),
            None,
        )

    def group_name(
        self, *, call: ast.Call, module: ParsedModule, python: PythonDeclarations
    ) -> str | None:
        """
        :param call: A call.
        :param module: The module calling.
        :param python: What the names in it stand for.
        :return: The word of the command group it builds, ``None`` when it builds none;
            an app named after its module is no group.
        """
        if final_name(expression=call.func) != CommandDeclaration.APP:
            return None
        name = self.keyword_text(
            call=call, keyword="name", module=module, python=python
        )
        return None if name is None or "." in name else name

    def groups(
        self, *, module: ParsedModule, python: PythonDeclarations
    ) -> Iterator[SurfaceEntry]:
        """
        :param module: A module.
        :param python: What the names in it stand for.
        :return: The command groups it builds.
        """
        for call in module.calls:
            name = self.group_name(call=call, module=module, python=python)
            if name is not None:
                yield SurfaceEntry(
                    kind=SurfaceKind.COMMAND_GROUP,
                    owner=PROGRAM,
                    label=name,
                    path=module.path,
                    line_number=call.lineno,
                )

    def owner_of(
        self,
        *,
        decorator: ast.expr,
        module: ParsedModule,
        python: PythonDeclarations,
    ) -> CommandOwner:
        """
        :param decorator: What declares a function to be a command.
        :param module: The module declaring it.
        :param python: What the names in it stand for.
        :return: The group built in *module* under the decorator's name, else *module*.
        """
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        variable = final_name(expression=target.value)
        for statement in module.tree.body:
            if (
                isinstance(statement, ast.Assign)
                and isinstance(statement.value, ast.Call)
                and variable
                in [final_name(expression=target) for target in statement.targets]
            ):
                name = self.group_name(
                    call=statement.value, module=module, python=python
                )
                if name is not None:
                    return CommandOwner(name=f"{PROGRAM} {name}", is_group=True)
        return CommandOwner(name=str(module.module), is_group=False)

    def decorated_commands(
        self, *, module: ParsedModule, python: PythonDeclarations
    ) -> Iterator[SurfaceEntry]:
        """
        :param module: A module.
        :param python: What the names in it stand for.
        :return: The commands its functions are decorated as, each with its flags.
        """
        for function in module.functions:
            for decorator in function.decorator_list:
                declaration = final_name(expression=decorator)
                target = (
                    decorator.func if isinstance(decorator, ast.Call) else decorator
                )
                if declaration not in COMMAND_DECORATORS or not isinstance(
                    target, ast.Attribute
                ):
                    continue
                owner = self.owner_of(decorator=decorator, module=module, python=python)
                invocation = owner.name
                if declaration == CommandDeclaration.COMMAND:
                    name = self.command_name(
                        decorator=decorator,
                        function=function,
                        module=module,
                        python=python,
                    )
                    invocation = f"{owner.name} {name}"
                    yield SurfaceEntry(
                        kind=owner.command_kind,
                        owner=owner.name,
                        label=name,
                        path=module.path,
                        line_number=function.lineno,
                    )
                for parameter in function.args.kwonlyargs:
                    yield SurfaceEntry(
                        kind=owner.flag_kind,
                        owner=invocation,
                        label=self.flag_name(
                            parameter=parameter, module=module, python=python
                        ),
                        path=module.path,
                        line_number=parameter.lineno,
                    )

    def command_name(
        self,
        *,
        decorator: ast.expr,
        function: ast.FunctionDef,
        module: ParsedModule,
        python: PythonDeclarations,
    ) -> str:
        """
        :param decorator: What declares *function* to be a command.
        :param function: The function.
        :param module: The module declaring it.
        :param python: What the names in it stand for.
        :return: The name the decorator gives, else the function's, as the command line
            spells it.
        """
        given = (
            self.keyword_text(
                call=decorator, keyword="name", module=module, python=python
            )
            if isinstance(decorator, ast.Call)
            else None
        )
        return given or function.name.strip("_").replace("_", "-")

    def flag_name(
        self, *, parameter: ast.arg, module: ParsedModule, python: PythonDeclarations
    ) -> str:
        """
        :param parameter: A keyword-only parameter of a command's function.
        :param module: The module declaring it.
        :param python: What the names in it stand for.
        :return: The option it is given by on the command line.
        """
        if parameter.annotation is not None:
            for node in ast.walk(parameter.annotation):
                if (
                    isinstance(node, ast.Call)
                    and final_name(expression=node.func) == CommandDeclaration.PARAMETER
                ):
                    name = self.keyword_text(
                        call=node, keyword="name", module=module, python=python
                    )
                    if name is not None:
                        return name
        return f"{FLAG_PREFIX}{parameter.arg.replace('_', '-')}"

    @staticmethod
    def parser_declarations(
        *, module: ParsedModule, python: PythonDeclarations
    ) -> Iterator[SurfaceEntry]:
        """
        :param module: A module.
        :param python: What the names in it stand for.
        :return: The commands and flags it declares on an argument parser.
        """
        for call in module.calls:
            declaration = final_name(expression=call.func)
            if not call.args:
                continue
            name = python.text_of(expression=call.args[0], module=module)
            if declaration == CommandDeclaration.ADD_PARSER and name is not None:
                yield SurfaceEntry(
                    kind=SurfaceKind.MODULE_SUBCOMMAND,
                    owner=str(module.module),
                    label=name,
                    path=module.path,
                    line_number=call.lineno,
                )
            if declaration == CommandDeclaration.ADD_ARGUMENT:
                for argument in call.args:
                    text = python.text_of(expression=argument, module=module)
                    if text is not None and text.startswith(FLAG_PREFIX):
                        yield SurfaceEntry(
                            kind=SurfaceKind.MODULE_FLAG,
                            owner=str(module.module),
                            label=text,
                            path=module.path,
                            line_number=call.lineno,
                        )

    @staticmethod
    def settings_flags(*, module: ParsedModule) -> Iterator[SurfaceEntry]:
        """
        :param module: A module.
        :return: The flags of each class whose fields are a command's options.
        """
        for declared in module.classes:
            if any(
                final_name(expression=decorator) == CommandDeclaration.PARAMETER
                for decorator in declared.node.decorator_list
            ):
                for field in declared.fields:
                    yield SurfaceEntry(
                        kind=SurfaceKind.MODULE_FLAG,
                        owner=str(module.module),
                        label=f"{FLAG_PREFIX}{field.target.id.replace('_', '-')}",
                        path=module.path,
                        line_number=field.lineno,
                    )

    @staticmethod
    def command_classes(*, python: PythonDeclarations) -> Iterator[SurfaceEntry]:
        """
        :param python: The version's declarations.
        :return: Every command declared as a class.
        """
        extended = {
            name
            for module in python.modules
            for declared in module.classes
            for name in declared.base_names
        }
        for declared in python.subclasses_of(BaseClassName.COMMAND):
            if declared.node.name in extended or declared.member_values:
                continue
            yield SurfaceEntry(
                kind=SurfaceKind.MODULE_SUBCOMMAND,
                owner=str(declared.module.module),
                label=HyphenatedClassName.word_start.sub(
                    "-", declared.node.name.removesuffix(BaseClassName.COMMAND)
                ).lower(),
                path=declared.module.path,
                line_number=declared.node.lineno,
            )


# %% the plugin


class PluginReader(SurfaceReader):
    """
    Finds the plugin's skills, hooks, scripts and their flags.
    """

    def read(self, *, files: VersionFiles) -> Iterator[SurfaceEntry]:
        for path in sorted(files.paths):
            if path.parts[:-2] == ("plugin", "skills") and path.name == "SKILL.md":
                yield SurfaceEntry(
                    kind=SurfaceKind.SKILL,
                    label=path.parent.name,
                    path=path,
                    line_number=1,
                )
        for path, text in files.texts_named(pattern="plugin/hooks/*.sh"):
            yield SurfaceEntry(
                kind=SurfaceKind.SCRIPT, label=path.name, path=path, line_number=1
            )
            for line_number, line in enumerate(text.splitlines(), start=1):
                flag, separator, action = line.strip().partition(")")
                if (
                    flag.startswith(FLAG_PREFIX)
                    and separator
                    and " " not in flag
                    and action[:1] in ("", " ")
                ):
                    yield SurfaceEntry(
                        kind=SurfaceKind.SCRIPT_FLAG,
                        owner=path.name,
                        label=flag,
                        path=path,
                        line_number=line_number,
                    )
        for path, text in files.texts_named(pattern="plugin/hooks/hooks.json"):
            yield from self.hooks(path=path, node=yaml.compose(text), event="")

    def hooks(
        self, *, path: PurePosixPath, node: yaml.Node | None, event: str
    ) -> Iterator[SurfaceEntry]:
        """
        :param path: The file of hook registrations.
        :param node: A part of it.
        :param event: The key the part stands under.
        :return: Every command registered in that part, under its event.
        """
        match node:
            case yaml.MappingNode(value=pairs):
                for key, value in pairs:
                    if key.value == "command":
                        yield SurfaceEntry(
                            kind=SurfaceKind.HOOK,
                            owner=event,
                            label=value.value.split()[-1],
                            path=path,
                            line_number=value.start_mark.line + 1,
                        )
                        continue
                    below = event if key.value in ("hooks", "matcher") else key.value
                    yield from self.hooks(path=path, node=value, event=below)
            case yaml.SequenceNode(value=items):
                for item in items:
                    yield from self.hooks(path=path, node=item, event=event)


# %% settings


class SettingsReader(SurfaceReader):
    """
    Finds environment variables, the keys of the files users write, and the inputs of
    the workflows they call.
    """

    def read(self, *, files: VersionFiles) -> Iterator[SurfaceEntry]:
        python = files.python
        for declared in python.subclasses_of(BaseClassName.ENVIRONMENT_VARIABLE):
            for variable in self.members(
                declared=declared, kind=SurfaceKind.ENVIRONMENT_VARIABLE, python=python
            ):
                if variable.label.startswith(tuple(OwnVariablePrefix)):
                    yield variable
        for name in ConfigurationClassName:
            if name in python.classes_by_name:
                yield from self.members(
                    declared=python.classes_by_name[name],
                    kind=SurfaceKind.CONFIGURATION_FIELD,
                    python=python,
                )
        for declared in python.subclasses_of(
            BaseClassName.MANIFEST_ENTRY, BaseClassName.POLICY_SECTION
        ):
            for field in declared.fields:
                yield SurfaceEntry(
                    kind=SurfaceKind.CONFIGURATION_FIELD,
                    owner=declared.node.name,
                    label=field.target.id,
                    path=declared.module.path,
                    line_number=field.lineno,
                )
        for path, text in files.texts_named(pattern="*.env.example"):
            for line_number, line in enumerate(text.splitlines(), start=1):
                name, separator, _ = line.partition("=")
                if separator and name.isidentifier():
                    yield SurfaceEntry(
                        kind=SurfaceKind.ENVIRONMENT_VARIABLE,
                        label=name,
                        path=path,
                        line_number=line_number,
                    )
        for path, text in files.texts_named(pattern="*/stack.toml"):
            for line_number, line in enumerate(text.splitlines(), start=1):
                name, separator, _ = line.partition("=")
                if separator and name.strip().isidentifier():
                    yield SurfaceEntry(
                        kind=SurfaceKind.CONFIGURATION_FIELD,
                        owner=path.name,
                        label=name.strip(),
                        path=path,
                        line_number=line_number,
                    )
        for path, text in files.texts_named(pattern=".github/workflows/*.yml"):
            yield from self.workflow_inputs(path=path, text=text)

    @staticmethod
    def members(
        *, declared: DeclaredClass, kind: SurfaceKind, python: PythonDeclarations
    ) -> Iterator[SurfaceEntry]:
        """
        :param declared: An enum.
        :param kind: What each of its members is.
        :param python: What the names in it stand for.
        :return: One entry per member, by its value.
        """
        for value in declared.member_values.values():
            key = value.elts[0] if isinstance(value, ast.Tuple) else value
            text = python.text_of(expression=key, module=declared.module)
            if text is not None:
                yield SurfaceEntry(
                    kind=kind,
                    label=text,
                    path=declared.module.path,
                    line_number=value.lineno,
                )

    @staticmethod
    def workflow_inputs(*, path: PurePosixPath, text: str) -> Iterator[SurfaceEntry]:
        """
        :param path: A workflow file.
        :param text: Its content.
        :return: The inputs and secrets a workflow calling it passes.
        """
        node = yaml.compose(text)
        for steps in (("workflow_call", "inputs"), ("workflow_call", "secrets")):
            found = node
            for key in ("on", *steps):
                pairs = found.value if isinstance(found, yaml.MappingNode) else []
                found = next(
                    (value for name, value in pairs if name.value == key), None
                )
            if isinstance(found, yaml.MappingNode):
                for name, _ in found.value:
                    yield SurfaceEntry(
                        kind=SurfaceKind.WORKFLOW_INPUT,
                        owner=path.name,
                        label=name.value,
                        path=path,
                        line_number=name.start_mark.line + 1,
                    )


# %% importable names and shipped files


class ImportableNameReader(SurfaceReader):
    """
    Finds the public classes and functions, each under the most specific kind it is.
    """

    def read(self, *, files: VersionFiles) -> Iterator[SurfaceEntry]:
        python = files.python
        for module in python.modules:
            for declared in module.classes:
                if declared.node.name.startswith("_"):
                    continue
                yield SurfaceEntry(
                    kind=self.kind_of(declared=declared, python=python),
                    label=declared.node.name,
                    path=module.path,
                    line_number=declared.node.lineno,
                )
            for function in module.functions:
                if function.name.startswith("_") or function.decorator_list:
                    continue
                yield SurfaceEntry(
                    kind=SurfaceKind.PUBLIC_FUNCTION,
                    label=function.name,
                    path=module.path,
                    line_number=function.lineno,
                )

    @staticmethod
    def kind_of(*, declared: DeclaredClass, python: PythonDeclarations) -> SurfaceKind:
        """
        :param declared: A class.
        :param python: The version it belongs to.
        :return: The most specific kind its bases make it.
        """
        ancestors = python.ancestor_names(declared=declared)
        if ancestors & {BaseClassName.SETUP_STEP, BaseClassName.SETUP_CHECK}:
            return SurfaceKind.SETUP_STEP
        if BaseClassName.PLAYBOOK_COMPONENT in declared.base_names:
            return SurfaceKind.PLAYBOOK_COMPONENT
        if BaseClassName.CODE_RULE_CHECKER in ancestors:
            return SurfaceKind.CODE_RULE_CHECKER
        return SurfaceKind.PUBLIC_CLASS


class ProjectTable(StrEnum):
    """
    The tables of a ``pyproject.toml`` that name what users install, as their headers
    are written.
    """

    PROJECT = "[project]"
    """
    The distribution's own metadata.
    """

    PROGRAMS = "[project.scripts]"
    """
    The programs it puts on the search path.
    """


class ShippedFileReader(SurfaceReader):
    """
    Finds the distributions, the programs they install and the templates they ship.
    """

    def read(self, *, files: VersionFiles) -> Iterator[SurfaceEntry]:
        for path in sorted(files.paths):
            if path.match("src/basstler/templates/*"):
                yield SurfaceEntry(
                    kind=SurfaceKind.TEMPLATE,
                    label=path.name,
                    path=path,
                    line_number=1,
                )
        for path, text in files.texts_named(pattern="pyproject.toml"):
            yield from self.project_entries(path=path, text=text)

    @staticmethod
    def project_entries(*, path: PurePosixPath, text: str) -> Iterator[SurfaceEntry]:
        """
        :param path: A ``pyproject.toml``.
        :param text: Its content.
        :return: The distribution it names and the programs that one installs.
        """
        table = ""
        for line_number, line in enumerate(text.splitlines(), start=1):
            if line.startswith("["):
                table = line.strip()
            name, separator, value = (part.strip() for part in line.partition("="))
            if not separator:
                continue
            if table == ProjectTable.PROJECT and name == "name":
                yield SurfaceEntry(
                    kind=SurfaceKind.DISTRIBUTION,
                    label=value.strip('"'),
                    path=path,
                    line_number=line_number,
                )
            if table == ProjectTable.PROGRAMS:
                yield SurfaceEntry(
                    kind=SurfaceKind.COMMAND_GROUP,
                    label=name,
                    path=path,
                    line_number=line_number,
                )


# %% all of them


@dataclass(frozen=True, kw_only=True)
class SurfaceReading:
    """
    Reads a version's whole public surface.
    """

    readers: tuple[SurfaceReader, ...] = (
        CommandReader(),
        PluginReader(),
        SettingsReader(),
        ImportableNameReader(),
        ShippedFileReader(),
    )
    """
    What finds each kind.
    """

    def surface_of(self, *, files: VersionFiles) -> PublicSurface:
        """
        :param files: A version.
        :return: Everything its users rely on.
        """
        return PublicSurface(
            entries=tuple(
                entry for reader in self.readers for entry in reader.read(files=files)
            )
        )
