"""
The ``basstler model-scale`` commands: showing and picking the scale a person's plan items
are recommended on.
"""

from __future__ import annotations

from pathlib import Path

from cyclopts import App

from basstler.exit_codes import ExitCode
from basstler.github.client import GitHubRestClient
from basstler.plan.exceptions import ModelScaleTableMissingError
from basstler.plan.model_scale import ModelScale, ModelScaleSetting, OwnScale
from basstler.plan.model_scale_store import ModelScaleStore
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""


class ModelScaleExitCode(ExitCode):
    """
    What a ``basstler model-scale`` command's exit status tells its caller.
    """

    SUCCESS = 0
    """
    The command did what it was asked.
    """


model_scale_app = App(
    name="model-scale",
    help="Show and pick the models your plan items are recommended on.",
)
"""
The ``model-scale`` command group.
"""


@model_scale_app.command(name="show")
def show_scale() -> ModelScaleExitCode:
    """
    Print your scale, with the model and effort it chooses for each difficulty: the one
    you picked, else the notes branch's default.
    """
    store = ModelScaleStore.from_session(
        project_root=Path.cwd(), client=GitHubRestClient()
    )
    logger.info(store.read_in_force().scale.describe())
    return ModelScaleExitCode.SUCCESS


@model_scale_app.command(name="set")
def set_scale(scale: ModelScale) -> ModelScaleExitCode:
    """
    Pick your own scale, which people sharing the notes branch do not share, and push the
    notes branch. The notes branch's default is picked too when you own the notes
    repository, or when GitHub does not name you.

    :param scale: The scale to pick: ``max`` on a Claude Max subscription.
    """
    store = ModelScaleStore.from_session(
        project_root=Path.cwd(), client=GitHubRestClient()
    )
    store.write(
        document=ModelScaleSetting(scale=scale),
        message=f"Set the model scale to {scale}",
    )
    return ModelScaleExitCode.SUCCESS


@model_scale_app.command(name="set-table")
def set_table(table_file: Path) -> ModelScaleExitCode:
    """
    Pick your own model and effort for every difficulty instead of a named scale, and push
    the notes branch. Nothing is pushed when the table is not valid.

    :param table_file: A YAML file with ``scale: own`` and, under ``choices``, a
        ``model`` and an ``effort`` for every difficulty.
    """
    setting = ModelScaleSetting.from_yaml(text=TextFile(path=table_file).read())
    if not isinstance(setting.scale, OwnScale):
        raise ModelScaleTableMissingError(
            table_file=table_file, own_scale_name=OwnScale.name
        )
    store = ModelScaleStore.from_session(
        project_root=Path.cwd(), client=GitHubRestClient()
    )
    store.write(document=setting, message="Set the model scale to your own table")
    return ModelScaleExitCode.SUCCESS
