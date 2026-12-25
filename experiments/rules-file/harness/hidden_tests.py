"""The hidden tests of ../../one-sentence, for chains of 24 requirements. usage: as there"""

import importlib.util
from pathlib import Path

PLACE = Path(__file__).resolve().parents[2] / "one-sentence/harness/hidden_tests.py"
spec = importlib.util.spec_from_file_location("hidden_tests_before", PLACE)
before = importlib.util.module_from_spec(spec)
spec.loader.exec_module(before)
before.STEPS = 24

if __name__ == "__main__":
    before.main()
