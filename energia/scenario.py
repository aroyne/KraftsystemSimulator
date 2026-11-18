"""Innlesing av scenariofiler (forutsetningene for Energia) fra mappen scenario/."""

import copy
from functools import lru_cache
from pathlib import Path

import yaml

SCENARIOMAPPE = Path(__file__).resolve().parent.parent / "scenario"


@lru_cache(maxsize=None)
def _les(navn):
    with open(SCENARIOMAPPE / f"{navn}.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def last_scenario(navn="energia_basis"):
    """Returnerer en kopi av scenarioet som en ordbok (dict), klar til å endres."""
    return copy.deepcopy(_les(navn))
