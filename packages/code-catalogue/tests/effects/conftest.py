"""
The facts of the sample functions.
"""

from __future__ import annotations

import pytest

from basstler.code_catalogue.effects.facts import FactsOfCommit

from basstler_testing.code_catalogue_sample import SampleCommits
from basstler_testing.constants.paths import CodeCatalogueSample


@pytest.fixture(scope="session")
def sample_facts(tmp_path_factory: pytest.TempPathFactory) -> FactsOfCommit:
    """
    :return: What every sample function does.
    """
    return FactsOfCommit.from_reader(
        SampleCommits.reader_of(
            tmp_path_factory.mktemp("effects"), CodeCatalogueSample.EFFECTS
        )
    )
