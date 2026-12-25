import sys
from pathlib import Path

# The tests import the program's modules, which stand next to this folder.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
