"""
The two repositories the pilot asks about, and the test groups its answers name.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from repository_run import RepositoryCopy, TestGroup

BASSTLER_GROUPS = (
    "stack",
    "rules",
    "notes",
    "github",
    "plan",
    "reviews",
    "git",
    "core",
    "orchestration",
    "review-triage",
    "recommender",
    "packaging",
    "build",
)
"""
The distributions whose tests the pilot runs, the slowest first; ``basstler`` and ``hub``
are left out for their running time.
"""

KRROOD_GROUPS = (
    "test_eql",
    "test_development_tools",
    "test_ormatic",
    "test_utils",
    "test_planning",
    "test_patterns",
    "test_symbolic_math",
    "test_eql_rdr",
    "test_class_diagram",
    "test_source_analysis",
    "test_rustworkx_utils",
    "test_ontomatic",
    "test_code_generation",
    "test_core_boundary",
    "test_symbol_graph",
)
"""
The test folders of krrood that run without its generated database layer or a robot.
"""


def basstler_copy(root: Path) -> RepositoryCopy:
    """
    A copy of basstler, installed by ``uv sync --all-packages`` in its own folder.
    """
    return RepositoryCopy(
        name="basstler",
        root=root,
        python=root / ".venv" / "bin" / "python",
        groups=tuple(
            TestGroup(
                name=name,
                folder=PurePosixPath("packages", name, "tests"),
                workers=2 if name in ("stack", "rules") else 0,
            )
            for name in BASSTLER_GROUPS
        ),
        source_pattern="packages/*/src",
    )


def krrood_copy(root: Path, python: Path) -> RepositoryCopy:
    """
    A copy of the repository holding krrood.

    :param python: An interpreter with krrood's requirements and without krrood.
    """
    return RepositoryCopy(
        name="krrood",
        root=root,
        python=python,
        groups=tuple(
            TestGroup(name=name, folder=PurePosixPath("test", "krrood_test", name))
            for name in KRROOD_GROUPS
        ),
        source_pattern="krrood/*/src",
        imports_from_sources=True,
    )
