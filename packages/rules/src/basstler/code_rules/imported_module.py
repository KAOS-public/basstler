"""
A checked source file as the module Python imports, for the checks that need the classes
it defines and not only its syntax.

Moved from krrood's development tools :cite:`krrood`.
"""

from __future__ import annotations

import abc
import importlib
import sys
import sysconfig
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from types import ModuleType

# %% the imported module


class QualifiedNamePart(StrEnum):
    """
    The parts of a qualified name that Python writes itself.
    """

    LOCALS = "<locals>"
    """
    Follows a function's name, in front of what is defined inside the function.
    """


@dataclass(frozen=True, kw_only=True)
class ImportedModule:
    """
    A source file as the module Python imports it, which tells whether a method
    implements an abstract method of a base class.
    """

    path: Path
    """
    The source file of the module.
    """

    @cached_property
    def module(self) -> ModuleType | None:
        """
        The module imported from :attr:`path`; none when it cannot be imported.
        """
        source = self.path.resolve()
        root = source.parent
        while (root / "__init__.py").is_file():
            root = root.parent
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        name = ".".join(source.relative_to(root).with_suffix("").parts)
        try:
            module = importlib.import_module(name.removesuffix(".__init__"))
        except KeyboardInterrupt:
            raise
        except BaseException:
            # Whatever the import raises, the exit of a script or pytest's skip included,
            # only the methods of this module go unchecked.
            return None
        if module.__file__ is None or Path(module.__file__).resolve() != source:
            return None
        return module

    def class_named(self, *, scope: tuple[str, ...]) -> type | None:
        """
        :param scope: The parts of a class's qualified name.
        :return: The class; none when it cannot be found, as for a class defined inside
            a function, or when *scope* is empty.
        """
        if not scope or self.module is None:
            return None
        found: ModuleType | type | None = self.module
        for name in scope:
            found = vars(found).get(name)
            if not isinstance(found, type):
                return None
        return found

    def defines(self, *, cls: type) -> bool:
        """
        :param cls: A class, of this module or of the same file imported by another name.
        :return: Whether :attr:`path` is the file defining it.
        """
        module = sys.modules.get(cls.__module__)
        file = None if module is None else vars(module).get("__file__")
        return file is not None and Path(file).resolve() == self.path.resolve()

    def implements_abstract_method(
        self, *, scope: tuple[str, ...], method_name: str
    ) -> bool:
        """
        :param scope: The parts of a class's qualified name.
        :param method_name: The name of a method of the class.
        :return: Whether the first base class defining *method_name* leaves it abstract.
        """
        for base in self.class_named(scope=scope).__mro__[1:]:
            if method_name in vars(base):
                return (
                    isinstance(base, abc.ABCMeta)
                    and method_name in base.__abstractmethods__
                )
        return False


# %% installed code


class InstallationDirectory(StrEnum):
    """
    The :func:`sysconfig.get_paths` keys of the directories installed code lies in.
    """

    STANDARD_LIBRARY = "stdlib"
    """
    The standard library's modules that run on any platform.
    """

    PLATFORM_STANDARD_LIBRARY = "platstdlib"
    """
    The standard library's modules built for this platform.
    """

    PURE_PACKAGES = "purelib"
    """
    The installed packages that run on any platform.
    """

    PLATFORM_PACKAGES = "platlib"
    """
    The installed packages built for this platform.
    """


@dataclass(frozen=True, kw_only=True)
class InstalledCode:
    """
    The standard library and the packages installed for the running interpreter, as
    opposed to the code of the repository being checked.
    """

    @cached_property
    def directories(self) -> tuple[Path, ...]:
        """
        The directories the standard library and the installed packages lie in.
        """
        paths = sysconfig.get_paths()
        return tuple(Path(paths[key]).resolve() for key in InstallationDirectory)

    def contains(self, *, cls: type) -> bool:
        """
        :return: Whether *cls* is built into the interpreter or defined in a module
            under :attr:`directories`.
        """
        module = sys.modules.get(cls.__module__)
        if module is None:
            return False
        file = vars(module).get("__file__")
        if file is None:
            return True
        path = Path(file).resolve()
        return any(path.is_relative_to(directory) for directory in self.directories)

    def defines_inherited_method(self, *, cls: type, method_name: str) -> bool:
        """
        :return: Whether a base class of *cls* that is installed code defines
            *method_name*.
        """
        return any(
            method_name in vars(base) and self.contains(cls=base)
            for base in cls.__mro__[1:]
        )
