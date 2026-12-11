"""Scheduling calculations, EWMA moisture feedback, and health trend math."""

from datetime import date, timedelta

import numpy as np

from plant_care.models import (
    MAX_WATERING_INTERVAL_DAYS,
    MIN_WATERING_INTERVAL_DAYS,
    SEASON_MULTIPLIERS,
    SOIL_MULTIPLIERS,
    SUNLIGHT_MULTIPLIERS,
    CareLog,
    CareScheduleItem,
    Plant,
)


def infer_season_from_date(target_date: date) -> str:
    """Return Northern Hemisphere season name for a date."""
    month = target_date.month
    if month in (3, 4, 5):
        return "spring"
    if month in (6, 7, 8):
        return "summer"
    if month in (9, 10, 11):
        return "autumn"
    return "winter"


def compute_ewma(values: list[float], alpha: float = 0.45) -> float | None:
    """Exponentially weighted moving average so newer moisture checks count more."""
    if not values:
        return None
    ewma = float(values[0])
    for val in values[1:]:
        ewma = alpha * float(val) + (1.0 - alpha) * ewma
    return ewma


def compute_adaptive_watering_interval(
    plant: Plant,
    care_logs: list[CareLog],
    season: str | None = None,
    reference_date: date | None = None,
) -> int:
    """Adjust base watering days using season, light, soil, and recent moisture."""
    today = reference_date or date.today()
    active_season = season or infer_season_from_date(today)

    season_factor = SEASON_MULTIPLIERS.get(active_season, 1.0)
    sun_factor = SUNLIGHT_MULTIPLIERS.get(plant.sunlight, 1.0)
    soil_factor = SOIL_MULTIPLIERS.get(plant.soil_type, 1.0)

    plant_logs = sorted(
        (log for log in care_logs if log.plant_id == plant.plant_id),
        key=lambda item: item.care_date,
    )
    ewma_moisture = compute_ewma([log.soil_moisture_pct for log in plant_logs])

    moisture_factor = 1.0
    if ewma_moisture is not None:
        # Drier than target -> negative adjustment so we water sooner.
        deficit = plant.target_moisture_pct - ewma_moisture
        # Cap adjustment at +/-25% so one odd reading doesn't swing the schedule wildly.
        adjustment = max(-0.25, min(0.25, -deficit * 0.005))
        moisture_factor = 1.0 + adjustment

    raw_days = (
        plant.base_watering_days
        * season_factor
        * sun_factor
        * soil_factor
        * moisture_factor
    )
    return max(
        MIN_WATERING_INTERVAL_DAYS,
        min(MAX_WATERING_INTERVAL_DAYS, int(round(raw_days))),
    )


def compute_recommended_water_ml(plant: Plant, season: str) -> float:
    """Estimate water volume in mL from pot surface area, soil, and season."""
    radius_cm = plant.pot_diameter_cm / 2.0
    area_cm2 = float(np.pi * (radius_cm ** 2))
    soil_need = 1.0 / SOIL_MULTIPLIERS.get(plant.soil_type, 1.0)
    season_need = 1.0 / SEASON_MULTIPLIERS.get(season, 1.0)
    ml = area_cm2 * 1.35 * (0.7 + 0.3 * soil_need) * (0.8 + 0.2 * season_need)
    return round(max(50.0, min(5000.0, ml)), 1)


def classify_urgency(days_until_due: int) -> str:
    if days_until_due < 0:
        return "OVERDUE"
    if days_until_due == 0:
        return "DUE_TODAY"
    if days_until_due <= 2:
        return "UPCOMING"
    return "SCHEDULED"


def compute_priority_score(
    days_until_due: int,
    interval_days: int,
    latest_health_score: float,
    latest_moisture_pct: float,
    target_moisture_pct: float,
) -> float:
    """Score task urgency (higher score means handle sooner)."""
    overdue_days = -days_until_due
    if overdue_days > 0:
        urgency = 50.0 + (overdue_days / max(1, interval_days)) * 40.0
    elif days_until_due == 0:
        urgency = 45.0
    else:
        urgency = max(0.0, 35.0 - (days_until_due * 6.0))

    health_bonus = max(0.0, (10.0 - latest_health_score) * 2.5)
    moisture_gap = max(0.0, (target_moisture_pct - latest_moisture_pct) * 0.35)
    return round(urgency + health_bonus + moisture_gap, 2)


def generate_care_schedule(
    plants: list[Plant],
    care_logs: list[CareLog],
    reference_date: date | None = None,
    season: str | None = None,
) -> list[CareScheduleItem]:
    """Build watering and fertilizing schedule sorted from highest priority down."""
    today = reference_date or date.today()
    active_season = season or infer_season_from_date(today)
    items: list[CareScheduleItem] = []

    for plant in plants:
        plant_logs = sorted(
            (log for log in care_logs if log.plant_id == plant.plant_id),
            key=lambda item: item.care_date,
        )
        last_health = plant_logs[-1].health_score if plant_logs else 8.0
        last_moisture = (
            plant_logs[-1].soil_moisture_pct
            if plant_logs
            else plant.target_moisture_pct
        )

        watering_logs = [log for log in plant_logs if log.care_type == "watering"]
        water_interval = compute_adaptive_watering_interval(
            plant, plant_logs, season=active_season, reference_date=today
        )
        if watering_logs:
            last_water = date.fromisoformat(watering_logs[-1].care_date)
            last_water_str: str | None = last_water.isoformat()
            next_water = last_water + timedelta(days=water_interval)
        else:
            last_water_str = None
            next_water = date.fromisoformat(plant.acquired_date) + timedelta(
                days=water_interval
            )

        water_delta = (next_water - today).days
        items.append(
            CareScheduleItem(
                plant_id=plant.plant_id,
                plant_name=plant.name,
                care_type="watering",
                last_care_date=last_water_str,
                adaptive_interval_days=water_interval,
                next_due_date=next_water.isoformat(),
                days_until_due=water_delta,
                urgency_status=classify_urgency(water_delta),
                priority_score=compute_priority_score(
                    water_delta,
                    water_interval,
                    last_health,
                    last_moisture,
                    plant.target_moisture_pct,
                ),
                recommended_water_ml=compute_recommended_water_ml(plant, active_season),
            )
        )

        # Plants need less fertilizer during winter dormancy.
        fert_logs = [log for log in plant_logs if log.care_type == "fertilizing"]
        fert_scale = 1.5 if active_season == "winter" else 1.0
        fert_interval = max(7, int(round(plant.base_fertilizing_days * fert_scale)))
        if fert_logs:
            last_fert = date.fromisoformat(fert_logs[-1].care_date)
            last_fert_str: str | None = last_fert.isoformat()
            next_fert = last_fert + timedelta(days=fert_interval)
        else:
            last_fert_str = None
            next_fert = date.fromisoformat(plant.acquired_date) + timedelta(
                days=fert_interval
            )

        fert_delta = (next_fert - today).days
        items.append(
            CareScheduleItem(
                plant_id=plant.plant_id,
                plant_name=plant.name,
                care_type="fertilizing",
                last_care_date=last_fert_str,
                adaptive_interval_days=fert_interval,
                next_due_date=next_fert.isoformat(),
                days_until_due=fert_delta,
                urgency_status=classify_urgency(fert_delta),
                priority_score=compute_priority_score(
                    fert_delta,
                    fert_interval,
                    last_health,
                    last_moisture,
                    plant.target_moisture_pct,
                )
                * 0.85,  # prioritize watering slightly ahead of feeding on ties
                recommended_water_ml=0.0,
            )
        )

    items.sort(key=lambda item: (-item.priority_score, item.days_until_due))
    return items


def compute_health_trend_slope(care_logs: list[CareLog]) -> float:
    """Linear slope of health_score per day via NumPy least-squares fit."""
    if len(care_logs) < 2:
        return 0.0
    ordered = sorted(care_logs, key=lambda item: item.care_date)
    start_day = date.fromisoformat(ordered[0].care_date)
    x_days = np.array(
        [(date.fromisoformat(log.care_date) - start_day).days for log in ordered],
        dtype=float,
    )
    y_health = np.array([log.health_score for log in ordered], dtype=float)

    if np.ptp(x_days) == 0.0:
        return 0.0

    slope, _ = np.polyfit(x_days, y_health, deg=1)
    return round(float(slope), 4)


def compute_watering_adherence_pct(plant: Plant, care_logs: list[CareLog]) -> float:
    """Share of watering gaps within +/- 2 days of the plant's base interval."""
    water_dates = sorted(
        date.fromisoformat(log.care_date)
        for log in care_logs
        if log.plant_id == plant.plant_id and log.care_type == "watering"
    )
    if len(water_dates) < 2:
        return 100.0

    on_time = 0
    gaps = len(water_dates) - 1
    for prev_d, curr_d in zip(water_dates, water_dates[1:]):
        if abs((curr_d - prev_d).days - plant.base_watering_days) <= 2:
            on_time += 1

    return round((on_time / gaps) * 100.0, 2)
