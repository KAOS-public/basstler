"""
Calls a function by its qualified name with each example's arguments, and fails unless it
gives the example's result.
"""

from __future__ import annotations

import inspect
import pkgutil
import sys
from pathlib import Path, PosixPath, PurePath, PurePosixPath

PATH_TYPES = {
    path_type.__name__: path_type
    for path_type in (Path, PosixPath, PurePath, PurePosixPath)
}
"""
The types an example's text may name.
"""


def main() -> None:
    """
    Check every example given on the command line.
    """
    function = pkgutil.resolve_name(sys.argv[1])
    for example in sys.argv[2:]:
        arguments, _, result = example.rpartition(" gives ")
        values = eval(f"[{arguments[1:-1]}]", dict(PATH_TYPES))
        parameters = list(inspect.signature(function).parameters.values())
        by_name = {
            parameter.name: value
            for parameter, value in zip(parameters, values, strict=False)
            if parameter.kind is parameter.KEYWORD_ONLY
        }
        in_order = values[: len(values) - len(by_name)]
        if repr(function(*in_order, **by_name)) != result:
            sys.exit(1)


if __name__ == "__main__":
    main()
