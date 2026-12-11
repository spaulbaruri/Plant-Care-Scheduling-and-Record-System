"""JSON database and CSV import/export helpers."""

import csv
import json
from pathlib import Path
from typing import Any

from plant_care.exceptions import DataImportError, StorageError
from plant_care.models import CareLog, Plant


def load_database(db_path: Path) -> tuple[list[Plant], list[CareLog]]:
    """Read plants and care logs from a JSON file, or return empty lists if new."""
    if not db_path.exists():
        return [], []
    try:
        raw = json.loads(db_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise StorageError(f"Expected a JSON object inside '{db_path}'.")
        plants = [Plant.from_dict(item) for item in raw.get("plants", [])]
        logs = [CareLog.from_dict(item) for item in raw.get("care_logs", [])]
        return plants, logs
    except StorageError:
        raise
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise StorageError(f"Could not read '{db_path}': {exc}") from exc


def save_database(
    db_path: Path, plants: list[Plant], care_logs: list[CareLog]
) -> None:
    """Write plants and logs to a temp file first so crashes don't corrupt data."""
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "plants": [p.to_dict() for p in plants],
            "care_logs": [log.to_dict() for log in care_logs],
        }
        tmp_path = db_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp_path.replace(db_path)
    except OSError as exc:
        raise StorageError(f"Could not write '{db_path}': {exc}") from exc


def read_csv_rows(csv_path: Path) -> list[dict[str, Any]]:
    """Load rows from a CSV file as dictionaries."""
    if not csv_path.exists():
        raise DataImportError(f"File not found: '{csv_path}'.")
    try:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise DataImportError(f"CSV file '{csv_path}' is missing a header row.")
            return [dict(row) for row in reader]
    except DataImportError:
        raise
    except (OSError, csv.Error, UnicodeDecodeError) as exc:
        raise DataImportError(f"Failed to read CSV '{csv_path}': {exc}") from exc


def export_plants_csv(csv_path: Path, plants: list[Plant]) -> None:
    fieldnames = [
        "plant_id",
        "name",
        "species",
        "sunlight",
        "soil_type",
        "base_watering_days",
        "base_fertilizing_days",
        "target_moisture_pct",
        "pot_diameter_cm",
        "acquired_date",
        "notes",
    ]
    _write_csv_dicts(csv_path, fieldnames, [p.to_dict() for p in plants])


def export_care_logs_csv(csv_path: Path, care_logs: list[CareLog]) -> None:
    fieldnames = [
        "log_id",
        "plant_id",
        "care_date",
        "care_type",
        "water_ml",
        "soil_moisture_pct",
        "health_score",
        "notes",
    ]
    _write_csv_dicts(csv_path, fieldnames, [log.to_dict() for log in care_logs])


def _write_csv_dicts(
    csv_path: Path, fieldnames: list[str], rows: list[dict[str, Any]]
) -> None:
    try:
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    except OSError as exc:
        raise StorageError(f"Could not write CSV '{csv_path}': {exc}") from exc
