"""Builds kibana/objects/<app>.ndjson for every app in APPS: the shared data view, then the app's
visualizations, saved searches, and dashboards, ready for Kibana > Stack Management > Saved objects > Import
(or setup.ps1).

    python -m kibana.build          # rewrite every .ndjson after changing kibana/

tests/test_kibana_objects.py checks every field against elasticsearch/index-template.json and that the
committed .ndjson files match this script.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import ModuleType

from kibana.apps import pdf_extractor, phonetic_validator, rudra, trinetra
from kibana.common import data_view

OBJECTS = Path(__file__).resolve().parent / "objects"
# Onboarding a new app: add its module here (docs/guides/onboarding.md). The key is the .ndjson's name, which setup.ps1 -App takes.
APPS: dict[str, ModuleType] = {"rudra": rudra, "phonetic-validator": phonetic_validator, "trinetra": trinetra,
                               "pdf-extractor": pdf_extractor}


def saved_objects(app: ModuleType) -> list[dict]:
    """The app's objects, each one after the objects it references."""
    return [data_view(), *app.saved_objects()]


def to_ndjson(objects: list[dict]) -> str:
    return "".join(json.dumps(o, ensure_ascii=False, sort_keys=True) + "\n" for o in objects)


def build_app(app: ModuleType, folder: Path = OBJECTS) -> Path:
    """Write one app's .ndjson into `folder` and return its path."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / app.NDJSON
    path.write_text(to_ndjson(saved_objects(app)), encoding="utf-8", newline="\n")
    return path


def build(folder: Path = OBJECTS) -> list[Path]:
    return [build_app(app, folder) for app in APPS.values()]


if __name__ == "__main__":  # pragma: no cover
    for path in build():
        print(f"Wrote {path}")
