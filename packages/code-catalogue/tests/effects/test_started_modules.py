"""
Tests that starting a module as the program is kept apart from importing it.
"""

from __future__ import annotations

from basstler.code_catalogue.effects.facts import FactsOfCommit
from basstler.code_catalogue.effects.observations import WorldChange
from basstler.code_catalogue.effects.values import WorldPart

# %% modules that ask whether they are the program


def test_only_the_started_module_runs_the_block_for_the_program(
    sample_facts: FactsOfCommit,
):
    """
    Python runs ``if __name__ == "__main__":`` of the module it starts, never on import.
    """
    changes_files = {
        function.unit.is_program: WorldChange(WorldPart.FILES) in function.effects
        for function in sample_facts.named("starting")
    }
    assert changes_files == {False: False, True: True}
