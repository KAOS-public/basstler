"""
The toy shop the flow tests record, and the steps they build trees from.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath

import basstler_testing

from basstler.environment import PythonVariable
from basstler.flows_from_tests.call_recorder import (
    RecorderVariable,
    RecordingFile,
    StepKind,
)
from basstler.flows_from_tests.call_tree import (
    CallStep,
    ProcessTrees,
    RecordingDirectory,
)
from basstler.flows_from_tests.changed_functions import FunctionCatalog, SourceChange
from basstler.flows_from_tests.test_run import RecorderSettings
from basstler.git.commit_range import FileVersions
from basstler.text_file import TextFile

DATASET = Path(basstler_testing.__file__).parent / "dataset" / "flows-from-tests"
"""
The shop before and after a change, and what runs it.
"""

SELLING = PurePosixPath("packages/shop/src/shop/selling.py")
"""
The module the change edits.
"""

RECEIPT = PurePosixPath("packages/shop/src/shop/receipt.py")
"""
The module a program of its own runs.
"""


class ShopFunction(StrEnum):
    """
    The shop's functions, as a call tree names them.
    """

    SELL = f"{SELLING}::Till.sell"
    GREET = f"{SELLING}::Till.greet"
    SUM_UP = f"{SELLING}::Till.sum_up"
    PRICE = f"{SELLING}::Till.price_with_tax"
    VOUCHER = f"{SELLING}::Till.give_voucher"
    PRINT = f"{SELLING}::Till.print_receipt"
    MAIN = f"{RECEIPT}::main"
    RECEIPT_TEXT = f"{RECEIPT}::receipt_text"


@dataclass(frozen=True)
class ShopVersion:
    """
    The shop on one side of the change.
    """

    directory: str
    """
    The side's directory in the dataset.
    """

    @property
    def root(self) -> Path:
        """
        The shop's workspace.
        """
        return DATASET / self.directory

    def text(self, path: PurePosixPath) -> str:
        """
        :return: The content of one of its files.
        """
        return TextFile(path=self.root / path).read()

    def record(self, recording: Path) -> CallStep:
        """
        Sell two articles while the calls are recorded.

        :param recording: The directory the processes write into.
        :return: The calls made.
        """
        test = "sells two articles"
        settings = RecorderSettings(root=str(self.root))
        TextFile(path=recording / RecordingFile.SETTINGS).write(
            text=json.dumps(settings.to_json())
        )
        subprocess.run(
            [sys.executable, str(DATASET / "runs" / "sell_two_articles.py")],
            env={
                **os.environ,
                RecorderVariable.DIRECTORY: str(recording),
                RecorderVariable.TEST: test,
                PythonVariable.IMPORT_PATH: os.pathsep.join(
                    (
                        str(DATASET / "runs"),
                        str(self.root / "packages" / "shop" / "src"),
                    )
                ),
                PythonVariable.NO_BYTECODE: "1",
            },
            check=True,
        )
        trees = RecordingDirectory(directory=recording).trees_by_test()[test]
        return ProcessTrees(
            trees=tuple(sorted(trees, key=lambda tree: tree.starts[0]))
        ).tree()


BASE, HEAD = ShopVersion("base"), ShopVersion("head")
"""
The shop before and after the change.
"""


def shop_change() -> SourceChange:
    """
    :return: What the change does to the shop.
    """
    return SourceChange(
        files=tuple(
            FileVersions(
                path=path, base_text=BASE.text(path), head_text=HEAD.text(path)
            )
            for path in (RECEIPT, SELLING)
        )
    )


def shop_catalog(version: ShopVersion) -> FunctionCatalog:
    """
    :return: The functions of one side.
    """
    return FunctionCatalog(
        texts={str(path): version.text(path) for path in (RECEIPT, SELLING)}
    )


def step(
    name: str, *children: CallStep, kind: StepKind = StepKind.FUNCTION
) -> CallStep:
    """
    :return: A step called once.
    """
    return CallStep(kind=kind, name=name, line=0, count=1, children=children)
