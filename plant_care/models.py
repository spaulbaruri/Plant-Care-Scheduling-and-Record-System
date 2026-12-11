"""Data classes and lookup constants for plants and care logs."""

from dataclasses import dataclass, field
from datetime import date
from typing import Any

VALID_SUNLIGHT_LEVELS = ("low", "medium", "high")
VALID_SEASONS = ("spring", "summer", "autumn", "winter")
VALID_SOIL_TYPES = ("sandy", "loamy", "peaty", "clay")
VALID_CARE_TYPES = (
    "watering",
    "fertilizing",
    "pruning",
    "repotting",
    "pest_check",
)

MIN_WATERING_INTERVAL_DAYS = 1
MAX_WATERING_INTERVAL_DAYS = 90
MIN_FERTILIZING_INTERVAL_DAYS = 7
MAX_FERTILIZING_INTERVAL_DAYS = 365
MIN_MOISTURE_PCT = 0.0
MAX_MOISTURE_PCT = 100.0
MIN_WATER_ML = 0.0
MAX_WATER_ML = 20000.0
MIN_HEALTH_SCORE = 1.0
MAX_HEALTH_SCORE = 10.0

# Multipliers < 1.0 mean water sooner; > 1.0 stretch out the interval.
SEASON_MULTIPLIERS = {
    "spring": 0.90,
    "summer": 0.75,
    "autumn": 1.10,
    "winter": 1.35,
}

SUNLIGHT_MULTIPLIERS = {
    "low": 1.25,
    "medium": 1.00,
    "high": 0.80,
}

SOIL_MULTIPLIERS = {
    "sandy": 0.85,  # drains fast
    "loamy": 1.00,
    "peaty": 1.10,  # holds water longer
    "clay": 1.20,
}


@dataclass
class Plant:
    """Stores a plant's baseline details and care targets."""

    plant_id: str
    name: str
    species: str
    sunlight: str = "medium"
    soil_type: str = "loamy"
    base_watering_days: int = 7
    base_fertilizing_days: int = 30
    target_moisture_pct: float = 50.0
    pot_diameter_cm: float = 15.0
    acquired_date: str = field(default_factory=lambda: date.today().isoformat())
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "plant_id": self.plant_id,
            "name": self.name,
            "species": self.species,
            "sunlight": self.sunlight,
            "soil_type": self.soil_type,
            "base_watering_days": self.base_watering_days,
            "base_fertilizing_days": self.base_fertilizing_days,
            "target_moisture_pct": self.target_moisture_pct,
            "pot_diameter_cm": self.pot_diameter_cm,
            "acquired_date": self.acquired_date,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Plant":
        return cls(
            plant_id=str(data["plant_id"]),
            name=str(data["name"]),
            species=str(data["species"]),
            sunlight=str(data.get("sunlight", "medium")),
            soil_type=str(data.get("soil_type", "loamy")),
            base_watering_days=int(data.get("base_watering_days", 7)),
            base_fertilizing_days=int(data.get("base_fertilizing_days", 30)),
            target_moisture_pct=float(data.get("target_moisture_pct", 50.0)),
            pot_diameter_cm=float(data.get("pot_diameter_cm", 15.0)),
            acquired_date=str(data.get("acquired_date", date.today().isoformat())),
            notes=str(data.get("notes", "")),
        )


@dataclass
class CareLog:
    """Single care event logged for a plant."""

    log_id: str
    plant_id: str
    care_date: str  # YYYY-MM-DD
    care_type: str
    water_ml: float = 0.0
    soil_moisture_pct: float = 50.0
    health_score: float = 8.0
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "log_id": self.log_id,
            "plant_id": self.plant_id,
            "care_date": self.care_date,
            "care_type": self.care_type,
            "water_ml": self.water_ml,
            "soil_moisture_pct": self.soil_moisture_pct,
            "health_score": self.health_score,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CareLog":
        return cls(
            log_id=str(data["log_id"]),
            plant_id=str(data["plant_id"]),
            care_date=str(data["care_date"]),
            care_type=str(data["care_type"]),
            water_ml=float(data.get("water_ml", 0.0)),
            soil_moisture_pct=float(data.get("soil_moisture_pct", 50.0)),
            health_score=float(data.get("health_score", 8.0)),
            notes=str(data.get("notes", "")),
        )


@dataclass
class CareScheduleItem:
    """Next calculated care task and urgency info for a plant."""

    plant_id: str
    plant_name: str
    care_type: str
    last_care_date: str | None
    adaptive_interval_days: int
    next_due_date: str
    days_until_due: int
    urgency_status: str
    priority_score: float
    recommended_water_ml: float


@dataclass
class PlantHealthSummary:
    """Per-plant stats and status note."""

    plant_id: str
    plant_name: str
    total_logs: int
    watering_count: int
    total_water_ml: float
    avg_water_ml: float
    avg_moisture_pct: float
    avg_health_score: float
    health_trend_slope: float
    adherence_rate_pct: float
    interpretation: str
