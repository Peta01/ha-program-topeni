"""scheduler.py se testuje bez Home Assistantu: importuje se přímo jako modul."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "custom_components" / "program_topeni"))
