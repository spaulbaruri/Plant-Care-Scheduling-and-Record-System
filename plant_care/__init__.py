"""Plant Care Scheduling and Record System backend package."""

from __future__ import annotations

import sys
from pathlib import Path

# Allow direct execution of this file (e.g., IDE Run button) without ModuleNotFoundError
if __package__ in (None, ""):
    _project_root = str(Path(__file__).resolve().parent.parent)
    if _project_root not in sys.path:
        sys.path.insert(0, _project_root)

from plant_care.exceptions import (
    DataImportError,
    DuplicateRecordError,
    PlantCareError,
    RecordNotFoundError,
    StorageError,
    ValidationError,
)
from plant_care.models import CareLog, CareScheduleItem, Plant, PlantHealthSummary
from plant_care.service import PlantCareService

__all__ = [
    "CareLog",
    "CareScheduleItem",
    "DataImportError",
    "DuplicateRecordError",
    "Plant",
    "PlantCareError",
    "PlantCareService",
    "PlantHealthSummary",
    "RecordNotFoundError",
    "StorageError",
    "ValidationError",
]

if __name__ == "__main__":
    from main import main

    main()
