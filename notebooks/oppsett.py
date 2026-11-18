"""Gjør simulatoren (mappen energia/) tilgjengelig for notebookene i denne mappen."""

import sys
from pathlib import Path

rot = str(Path(__file__).resolve().parent.parent)
if rot not in sys.path:
    sys.path.insert(0, rot)
