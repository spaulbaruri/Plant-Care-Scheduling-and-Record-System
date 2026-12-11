"""Clean and normalize raw CSV rows before loading them into the database."""

import math
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from plant_care.models import (
    MAX_FERTILIZING_INTERVAL_DAYS,
    MAX_HEALTH_SCORE,
    MAX_MOISTURE_PCT,
    MAX_WATERING_INTERVAL_DAYS,
    MAX_WATER_ML,
    MIN_FERTILIZING_INTERVAL_DAYS,
    MIN_HEALTH_SCORE,
    MIN_MOISTURE_PCT,
    MIN_WATERING_INTERVAL_DAYS,
    MIN_WATER_ML,
    VALID_CARE_TYPES,
    VALID_SOIL_TYPES,
    VALID_SUNLIGHT_LEVELS,
    CareLog,
    Plant,
)

SUNLIGHT_ALIASES = {
    "low": "low",
    "shade": "low",
    "indirect": "medium",
    "med": "medium",
    "medium": "medium",
    "moderate": "medium",
    "bright": "high",
    "full": "high",
    "high": "high",
    "direct": "high",
}

SOIL_ALIASES = {
    "sand": "sandy",
    "sandy": "sandy",
    "cactus": "sandy",
    "loam": "loamy",
    "loamy": "loamy",
    "potting": "loamy",
    "universal": "loamy",
    "peat": "peaty",
    "peaty": "peaty",
    "clay": "clay",
}

CARE_TYPE_ALIASES = {
    "water": "watering",
    "watered": "watering",
    "watering": "watering",
    "irrigate": "watering",
    "fertilize": "fertilizing",
    "fertilizer": "fertilizing",
    "fertilizing": "fertilizing",
    "feed": "fertilizing",
    "prune": "pruning",
    "pruned": "pruning",
    "pruning": "pruning",
    "trim": "pruning",
    "repot": "repotting",
    "repotting": "repotting",
    "pest": "pest_check",
    "pest check": "pest_check",
    "pest_check": "pest_check",
}

# Try ISO first, then DD/MM formats before US MM/DD to stay consistent
DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%b %d, %Y",
    "%B %d, %Y",
)

MISSING_TOKENS = {"", "na", "n/a", "null", "none", "nan", "-"}


@dataclass
class CleaningReport:
    """Summary counts from cleaning an imported dataset."""

    total_rows_read: int = 0
    rows_kept: int = 0
    duplicates_removed: int = 0
    rows_dropped_invalid: int = 0
    missing_values_imputed: int = 0
    outliers_clamped: int = 0
    dates_standardized: int = 0
    categories_normalized: int = 0
    notes: list[str] = field(default_factory=list)


def parse_flexible_date(
    raw_value: Any, fallback: date | None = None
) -> tuple[str | None, bool]:
    """Convert common date strings into YYYY-MM-DD format."""
    if raw_value is None:
        return (fallback.isoformat(), True) if fallback else (None, False)
    text = str(raw_value).strip()
    if text.lower() in MISSING_TOKENS:
        return (fallback.isoformat(), True) if fallback else (None, False)

    try:
        return date.fromisoformat(text).isoformat(), False
    except ValueError:
        pass

    for fmt in DATE_FORMATS[1:]:
        try:
            parsed = datetime.strptime(text, fmt).date()
            return parsed.isoformat(), True
        except ValueError:
            continue

    return (fallback.isoformat(), True) if fallback else (None, False)


def _to_float_or_none(value: Any) -> float | None:
    """Strip units like '%', 'ml', 'cm' and parse a float if possible."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in MISSING_TOKENS:
        return None
    for unit in ("%", "ml", "cm", "days", "day"):
        text = text.replace(unit, "")
    try:
        num = float(text.strip())
        return num if math.isfinite(num) else None
    except ValueError:
        return None


def _clamp(value: float, low: float, high: float) -> tuple[float, bool]:
    if value < low:
        return low, True
    if value > high:
        return high, True
    return value, False


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).strip().split())


def clean_plant_records(
    raw_rows: list[dict[str, Any]],
    reference_date: date | None = None,
) -> tuple[list[Plant], CleaningReport]:
    """Clean raw plant rows: drop blanks/dupes, fix categories, clamp outliers."""
    report = CleaningReport(total_rows_read=len(raw_rows))
    today = reference_date or date.today()
    seen_ids: set[str] = set()
    cleaned_plants: list[Plant] = []

    for row_num, row in enumerate(raw_rows, start=1):
        plant_id = _clean_text(row.get("plant_id")).upper()
        name = _clean_text(row.get("name")).title()
        species = _clean_text(row.get("species"))

        if not plant_id or not name:
            report.rows_dropped_invalid += 1
            report.notes.append(f"Row {row_num}: skipped (missing plant_id or name).")
            continue

        if plant_id in seen_ids:
            report.duplicates_removed += 1
            report.notes.append(f"Row {row_num}: duplicate plant_id '{plant_id}' skipped.")
            continue

        if not species:
            species = "Unknown Species"
            report.missing_values_imputed += 1

        raw_sun = _clean_text(row.get("sunlight")).lower()
        sunlight = SUNLIGHT_ALIASES.get(raw_sun)
        if sunlight is None:
            sunlight = "medium"
            report.missing_values_imputed += 1
        elif sunlight != raw_sun or raw_sun not in VALID_SUNLIGHT_LEVELS:
            report.categories_normalized += 1

        raw_soil = _clean_text(row.get("soil_type")).lower()
        soil_type = SOIL_ALIASES.get(raw_soil)
        if soil_type is None:
            soil_type = "loamy"
            report.missing_values_imputed += 1
        elif soil_type != raw_soil or raw_soil not in VALID_SOIL_TYPES:
            report.categories_normalized += 1

        water_days_num = _to_float_or_none(row.get("base_watering_days"))
        if water_days_num is None:
            water_days = 7
            report.missing_values_imputed += 1
        else:
            clamped, changed = _clamp(
                round(water_days_num),
                float(MIN_WATERING_INTERVAL_DAYS),
                float(MAX_WATERING_INTERVAL_DAYS),
            )
            water_days = int(clamped)
            if changed:
                report.outliers_clamped += 1
                report.notes.append(
                    f"Plant '{plant_id}': base_watering_days {water_days_num} clamped to {water_days}."
                )

        fert_days_num = _to_float_or_none(row.get("base_fertilizing_days"))
        if fert_days_num is None:
            fert_days = 30
            report.missing_values_imputed += 1
        else:
            clamped, changed = _clamp(
                round(fert_days_num),
                float(MIN_FERTILIZING_INTERVAL_DAYS),
                float(MAX_FERTILIZING_INTERVAL_DAYS),
            )
            fert_days = int(clamped)
            if changed:
                report.outliers_clamped += 1

        moisture_num = _to_float_or_none(row.get("target_moisture_pct"))
        if moisture_num is None:
            target_moisture = 50.0
            report.missing_values_imputed += 1
        else:
            target_moisture, changed = _clamp(
                moisture_num, MIN_MOISTURE_PCT, MAX_MOISTURE_PCT
            )
            if changed:
                report.outliers_clamped += 1
                report.notes.append(
                    f"Plant '{plant_id}': target_moisture_pct {moisture_num} clamped to {target_moisture}."
                )

        pot_num = _to_float_or_none(row.get("pot_diameter_cm"))
        if pot_num is None:
            pot_cm = 15.0
            report.missing_values_imputed += 1
        else:
            pot_cm, changed = _clamp(pot_num, 4.0, 200.0)
            if changed:
                report.outliers_clamped += 1

        acquired_iso, reformatted = parse_flexible_date(
            row.get("acquired_date"), fallback=today
        )
        assert acquired_iso is not None
        if reformatted:
            report.dates_standardized += 1
        if date.fromisoformat(acquired_iso) > today:
            acquired_iso = today.isoformat()
            report.outliers_clamped += 1
            report.notes.append(
                f"Plant '{plant_id}': future acquired_date capped to {acquired_iso}."
            )

        seen_ids.add(plant_id)
        cleaned_plants.append(
            Plant(
                plant_id=plant_id,
                name=name,
                species=species,
                sunlight=sunlight,
                soil_type=soil_type,
                base_watering_days=water_days,
                base_fertilizing_days=fert_days,
                target_moisture_pct=round(target_moisture, 2),
                pot_diameter_cm=round(pot_cm, 2),
                acquired_date=acquired_iso,
                notes=_clean_text(row.get("notes")),
            )
        )

    report.rows_kept = len(cleaned_plants)
    return cleaned_plants, report


def clean_care_log_records(
    raw_rows: list[dict[str, Any]],
    valid_plant_ids: set[str] | None = None,
    reference_date: date | None = None,
) -> tuple[list[CareLog], CleaningReport]:
    """Clean raw care log rows and fill missing numbers using dataset medians."""
    report = CleaningReport(total_rows_read=len(raw_rows))
    today = reference_date or date.today()
    seen_ids: set[str] = set()
    staged_rows: list[dict[str, Any]] = []

    moisture_samples: list[float] = []
    health_samples: list[float] = []

    for row_num, row in enumerate(raw_rows, start=1):
        log_id = _clean_text(row.get("log_id")).upper()
        plant_id = _clean_text(row.get("plant_id")).upper()

        if not log_id or not plant_id:
            report.rows_dropped_invalid += 1
            report.notes.append(f"Log row {row_num}: skipped (missing log_id or plant_id).")
            continue

        if valid_plant_ids is not None and plant_id not in valid_plant_ids:
            report.rows_dropped_invalid += 1
            report.notes.append(
                f"Log row {row_num}: skipped (unknown plant_id '{plant_id}')."
            )
            continue

        if log_id in seen_ids:
            report.duplicates_removed += 1
            report.notes.append(f"Log row {row_num}: duplicate log_id '{log_id}' skipped.")
            continue

        care_date_iso, reformatted = parse_flexible_date(row.get("care_date"))
        if care_date_iso is None:
            report.rows_dropped_invalid += 1
            report.notes.append(f"Log row {row_num}: skipped (bad care_date).")
            continue
        if reformatted:
            report.dates_standardized += 1
        if date.fromisoformat(care_date_iso) > today:
            care_date_iso = today.isoformat()
            report.outliers_clamped += 1

        raw_care = _clean_text(row.get("care_type")).lower()
        care_type = CARE_TYPE_ALIASES.get(raw_care)
        if care_type is None:
            care_type = "watering"
            report.missing_values_imputed += 1
        elif care_type != raw_care or raw_care not in VALID_CARE_TYPES:
            report.categories_normalized += 1

        water_ml = _to_float_or_none(row.get("water_ml"))
        moisture = _to_float_or_none(row.get("soil_moisture_pct"))
        health = _to_float_or_none(row.get("health_score"))

        if moisture is not None:
            clamped_m, _ = _clamp(moisture, MIN_MOISTURE_PCT, MAX_MOISTURE_PCT)
            moisture_samples.append(clamped_m)
        if health is not None:
            clamped_h, _ = _clamp(health, MIN_HEALTH_SCORE, MAX_HEALTH_SCORE)
            health_samples.append(clamped_h)

        seen_ids.add(log_id)
        staged_rows.append(
            {
                "log_id": log_id,
                "plant_id": plant_id,
                "care_date": care_date_iso,
                "care_type": care_type,
                "water_ml": water_ml,
                "moisture": moisture,
                "health": health,
                "notes": _clean_text(row.get("notes")),
            }
        )

    # Use median instead of mean so extreme readings don't skew imputed values
    moisture_median = (
        sorted(moisture_samples)[len(moisture_samples) // 2]
        if moisture_samples
        else 50.0
    )
    health_median = (
        sorted(health_samples)[len(health_samples) // 2]
        if health_samples
        else 8.0
    )

    cleaned_logs: list[CareLog] = []
    for entry in staged_rows:
        water_val = entry["water_ml"]
        if water_val is None:
            water_final = 250.0 if entry["care_type"] == "watering" else 0.0
            report.missing_values_imputed += 1
        else:
            water_final, changed = _clamp(water_val, MIN_WATER_ML, MAX_WATER_ML)
            if changed:
                report.outliers_clamped += 1
            if entry["care_type"] == "watering" and water_final <= 0.0:
                water_final = 250.0
                report.outliers_clamped += 1

        moisture_val = entry["moisture"]
        if moisture_val is None:
            moisture_final = moisture_median
            report.missing_values_imputed += 1
        else:
            moisture_final, changed = _clamp(
                moisture_val, MIN_MOISTURE_PCT, MAX_MOISTURE_PCT
            )
            if changed:
                report.outliers_clamped += 1

        health_val = entry["health"]
        if health_val is None:
            health_final = health_median
            report.missing_values_imputed += 1
        else:
            health_final, changed = _clamp(
                health_val, MIN_HEALTH_SCORE, MAX_HEALTH_SCORE
            )
            if changed:
                report.outliers_clamped += 1

        cleaned_logs.append(
            CareLog(
                log_id=entry["log_id"],
                plant_id=entry["plant_id"],
                care_date=entry["care_date"],
                care_type=entry["care_type"],
                water_ml=round(water_final, 2),
                soil_moisture_pct=round(moisture_final, 2),
                health_score=round(health_final, 2),
                notes=entry["notes"],
            )
        )

    report.rows_kept = len(cleaned_logs)
    return cleaned_logs, report
