"""Input validation helpers and console prompt loop."""

import math
import re
from datetime import date, datetime
from typing import Callable, Iterable, TypeVar

from plant_care.exceptions import ValidationError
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
    VALID_SEASONS,
    VALID_SOIL_TYPES,
    VALID_SUNLIGHT_LEVELS,
    CareLog,
    Plant,
)

T = TypeVar("T")

_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{2,32}$")


def validate_non_empty_string(value: object, field: str, max_len: int = 100) -> str:
    """Check that value is a non-blank string within max_len."""
    if not isinstance(value, str):
        raise ValidationError(field, value, "must be text.")
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        raise ValidationError(field, value, "cannot be empty.")
    if len(cleaned) > max_len:
        raise ValidationError(field, value, f"too long (max {max_len} chars).")
    return cleaned


def validate_identifier(value: object, field: str = "plant_id") -> str:
    """Validate an ID like PLT-01 or LOG_12 (2-32 chars)."""
    text = validate_non_empty_string(value, field, max_len=32).upper()
    if not _ID_PATTERN.match(text):
        raise ValidationError(
            field,
            value,
            "use 2-32 characters (letters, numbers, '-' or '_').",
        )
    return text


def validate_date_iso(
    value: object,
    field: str = "date",
    allow_future: bool = True,
    reference_date: date | None = None,
) -> str:
    """Check that a date is valid and formatted as YYYY-MM-DD."""
    if isinstance(value, date) and not isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = date.fromisoformat(value.strip())
        except ValueError as exc:
            raise ValidationError(
                field, value, "use a real calendar date in YYYY-MM-DD format."
            ) from exc
    else:
        raise ValidationError(field, value, "expected a YYYY-MM-DD date string.")

    today = reference_date or date.today()
    if not allow_future and parsed > today:
        raise ValidationError(
            field,
            parsed.isoformat(),
            f"cannot be after {today.isoformat()}.",
        )
    return parsed.isoformat()


def validate_int_range(value: object, field: str, min_val: int, max_val: int) -> int:
    """Validate an integer inside [min_val, max_val]."""
    if isinstance(value, bool):
        raise ValidationError(field, value, "boolean is not allowed here.")
    if isinstance(value, float) and not value.is_integer():
        raise ValidationError(field, value, "must be a whole number.")
    try:
        num = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValidationError(field, value, "must be an integer.") from exc

    if num < min_val or num > max_val:
        raise ValidationError(field, value, f"must be between {min_val} and {max_val}.")
    return num


def validate_float_range(
    value: object, field: str, min_val: float, max_val: float
) -> float:
    """Validate a finite number inside [min_val, max_val]."""
    if isinstance(value, bool):
        raise ValidationError(field, value, "boolean is not allowed here.")
    try:
        num = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValidationError(field, value, "must be a number.") from exc

    if not math.isfinite(num):
        raise ValidationError(field, value, "must be a finite number.")
    if num < min_val or num > max_val:
        raise ValidationError(field, value, f"must be between {min_val} and {max_val}.")
    return round(num, 2)


def validate_choice(value: object, field: str, allowed: Iterable[str]) -> str:
    """Check that value matches one of the allowed options (case-insensitive)."""
    options = tuple(allowed)
    text = validate_non_empty_string(value, field).lower()
    if text not in options:
        raise ValidationError(field, value, f"choose one of: {', '.join(options)}.")
    return text


def validate_season(season: object) -> str:
    return validate_choice(season, "season", VALID_SEASONS)


def validate_plant(plant: Plant, reference_date: date | None = None) -> Plant:
    """Validate and clean fields on a Plant object before saving."""
    return Plant(
        plant_id=validate_identifier(plant.plant_id, "plant_id"),
        name=validate_non_empty_string(plant.name, "name", max_len=60),
        species=validate_non_empty_string(plant.species, "species", max_len=80),
        sunlight=validate_choice(plant.sunlight, "sunlight", VALID_SUNLIGHT_LEVELS),
        soil_type=validate_choice(plant.soil_type, "soil_type", VALID_SOIL_TYPES),
        base_watering_days=validate_int_range(
            plant.base_watering_days,
            "base_watering_days",
            MIN_WATERING_INTERVAL_DAYS,
            MAX_WATERING_INTERVAL_DAYS,
        ),
        base_fertilizing_days=validate_int_range(
            plant.base_fertilizing_days,
            "base_fertilizing_days",
            MIN_FERTILIZING_INTERVAL_DAYS,
            MAX_FERTILIZING_INTERVAL_DAYS,
        ),
        target_moisture_pct=validate_float_range(
            plant.target_moisture_pct,
            "target_moisture_pct",
            MIN_MOISTURE_PCT,
            MAX_MOISTURE_PCT,
        ),
        pot_diameter_cm=validate_float_range(
            plant.pot_diameter_cm, "pot_diameter_cm", 4.0, 200.0
        ),
        acquired_date=validate_date_iso(
            plant.acquired_date,
            "acquired_date",
            allow_future=False,
            reference_date=reference_date,
        ),
        notes=plant.notes.strip()[:300] if isinstance(plant.notes, str) else "",
    )


def validate_care_log(log: CareLog, reference_date: date | None = None) -> CareLog:
    """Validate a CareLog object before adding it to storage."""
    care_type = validate_choice(log.care_type, "care_type", VALID_CARE_TYPES)
    water_ml = validate_float_range(log.water_ml, "water_ml", MIN_WATER_ML, MAX_WATER_ML)
    if care_type == "watering" and water_ml <= 0.0:
        raise ValidationError(
            "water_ml",
            log.water_ml,
            "watering entries need a water amount above 0 mL.",
        )

    return CareLog(
        log_id=validate_identifier(log.log_id, "log_id"),
        plant_id=validate_identifier(log.plant_id, "plant_id"),
        care_date=validate_date_iso(
            log.care_date,
            "care_date",
            allow_future=False,
            reference_date=reference_date,
        ),
        care_type=care_type,
        water_ml=water_ml,
        soil_moisture_pct=validate_float_range(
            log.soil_moisture_pct,
            "soil_moisture_pct",
            MIN_MOISTURE_PCT,
            MAX_MOISTURE_PCT,
        ),
        health_score=validate_float_range(
            log.health_score, "health_score", MIN_HEALTH_SCORE, MAX_HEALTH_SCORE
        ),
        notes=log.notes.strip()[:300] if isinstance(log.notes, str) else "",
    )


def prompt_validated_input(
    prompt_text: str,
    validator: Callable[[str], T],
    default: str | None = None,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> T:
    """Keep asking for input until validator accepts it."""
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = input_fn(f"{prompt_text}{suffix}: ").strip()
        if not raw and default is not None:
            raw = default
        try:
            return validator(raw)
        except ValidationError as exc:
            output_fn(f"  Error: {exc}")
