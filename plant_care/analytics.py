"""Summary statistics and plain-text plant health notes."""

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from plant_care.algorithms import (
    compute_health_trend_slope,
    compute_watering_adherence_pct,
)
from plant_care.models import CareLog, CareScheduleItem, Plant, PlantHealthSummary


@dataclass
class FleetAnalytics:
    total_plants: int
    total_care_logs: int
    total_water_liters: float
    water_ml_stats: dict[str, float]
    moisture_pct_stats: dict[str, float]
    health_score_stats: dict[str, float]
    urgency_counts: dict[str, int]
    care_type_counts: dict[str, int]
    species_breakdown: list[dict[str, Any]]
    plant_summaries: list[PlantHealthSummary]
    overall_interpretation: list[str]


def _describe_series(values: np.ndarray) -> dict[str, float]:
    if values.size == 0:
        return {"mean": 0.0, "median": 0.0, "std": 0.0, "min": 0.0, "max": 0.0}
    return {
        "mean": round(float(np.mean(values)), 2),
        "median": round(float(np.median(values)), 2),
        "std": round(float(np.std(values, ddof=0)), 2),
        "min": round(float(np.min(values)), 2),
        "max": round(float(np.max(values)), 2),
    }


def interpret_plant_health(
    plant: Plant,
    avg_moisture: float,
    avg_health: float,
    trend_slope: float,
    adherence_pct: float,
) -> str:
    """Turn numeric averages and trends into a short status note."""
    notes: list[str] = []

    if avg_health >= 8.0:
        notes.append("Doing well")
    elif avg_health >= 6.0:
        notes.append("Fair condition")
    else:
        notes.append("Needs attention")

    if trend_slope >= 0.02:
        notes.append("trending up")
    elif trend_slope <= -0.02:
        notes.append("trending down")
    else:
        notes.append("steady")

    diff = avg_moisture - plant.target_moisture_pct
    if diff < -10.0:
        notes.append("soil drier than target")
    elif diff > 10.0:
        notes.append("soil wetter than target")
    else:
        notes.append("moisture near target")

    if adherence_pct < 60.0:
        notes.append("irregular watering")

    return ", ".join(notes) + "."


def analyze_care_records(
    plants: list[Plant],
    care_logs: list[CareLog],
    schedule_items: list[CareScheduleItem],
) -> FleetAnalytics:
    """Compute overall and per-plant statistics from logs and schedules."""
    watering_ml = np.array(
        [log.water_ml for log in care_logs if log.care_type == "watering"],
        dtype=float,
    )
    moistures = np.array([log.soil_moisture_pct for log in care_logs], dtype=float)
    health_scores = np.array([log.health_score for log in care_logs], dtype=float)

    urgency_counts = {"OVERDUE": 0, "DUE_TODAY": 0, "UPCOMING": 0, "SCHEDULED": 0}
    for item in schedule_items:
        urgency_counts[item.urgency_status] = urgency_counts.get(item.urgency_status, 0) + 1

    care_type_counts: dict[str, int] = {}
    for log in care_logs:
        care_type_counts[log.care_type] = care_type_counts.get(log.care_type, 0) + 1

    plant_summaries: list[PlantHealthSummary] = []
    for plant in plants:
        p_logs = [log for log in care_logs if log.plant_id == plant.plant_id]
        p_water = [log.water_ml for log in p_logs if log.care_type == "watering"]
        p_moist = [log.soil_moisture_pct for log in p_logs]
        p_health = [log.health_score for log in p_logs]

        avg_water = round(float(np.mean(p_water)), 2) if p_water else 0.0
        total_water = round(float(np.sum(p_water)), 2) if p_water else 0.0
        avg_moist = (
            round(float(np.mean(p_moist)), 2) if p_moist else plant.target_moisture_pct
        )
        avg_health = round(float(np.mean(p_health)), 2) if p_health else 8.0
        slope = compute_health_trend_slope(p_logs)
        adherence = compute_watering_adherence_pct(plant, p_logs)

        plant_summaries.append(
            PlantHealthSummary(
                plant_id=plant.plant_id,
                plant_name=plant.name,
                total_logs=len(p_logs),
                watering_count=len(p_water),
                total_water_ml=total_water,
                avg_water_ml=avg_water,
                avg_moisture_pct=avg_moist,
                avg_health_score=avg_health,
                health_trend_slope=slope,
                adherence_rate_pct=adherence,
                interpretation=interpret_plant_health(
                    plant, avg_moist, avg_health, slope, adherence
                ),
            )
        )

    species_breakdown: list[dict[str, Any]] = []
    if plants:
        plant_df = pd.DataFrame([p.to_dict() for p in plants])
        summary_df = pd.DataFrame(
            [
                {
                    "plant_id": s.plant_id,
                    "avg_health_score": s.avg_health_score,
                    "total_water_ml": s.total_water_ml,
                }
                for s in plant_summaries
            ]
        )
        merged = plant_df.merge(summary_df, on="plant_id", how="left")
        grouped = (
            merged.groupby("species", as_index=False)
            .agg(
                plant_count=("plant_id", "count"),
                avg_health=("avg_health_score", "mean"),
                total_water_ml=("total_water_ml", "sum"),
            )
            .sort_values(by=["plant_count", "avg_health"], ascending=[False, False])
        )
        for row in grouped.to_dict(orient="records"):
            species_breakdown.append(
                {
                    "species": str(row["species"]),
                    "plant_count": int(row["plant_count"]),
                    "avg_health": round(float(row["avg_health"]), 2),
                    "total_water_ml": round(float(row["total_water_ml"]), 2),
                }
            )

    water_stats = _describe_series(watering_ml)
    moisture_stats = _describe_series(moistures)
    health_stats = _describe_series(health_scores)
    total_water_liters = round(float(np.sum(watering_ml)) / 1000.0, 3)

    interpretations = _build_fleet_interpretations(
        plants,
        care_logs,
        urgency_counts,
        health_stats,
        plant_summaries,
        total_water_liters,
    )

    return FleetAnalytics(
        total_plants=len(plants),
        total_care_logs=len(care_logs),
        total_water_liters=total_water_liters,
        water_ml_stats=water_stats,
        moisture_pct_stats=moisture_stats,
        health_score_stats=health_stats,
        urgency_counts=urgency_counts,
        care_type_counts=care_type_counts,
        species_breakdown=species_breakdown,
        plant_summaries=plant_summaries,
        overall_interpretation=interpretations,
    )


def _build_fleet_interpretations(
    plants: list[Plant],
    care_logs: list[CareLog],
    urgency_counts: dict[str, int],
    health_stats: dict[str, float],
    plant_summaries: list[PlantHealthSummary],
    total_water_liters: float,
) -> list[str]:
    if not plants:
        return ["No plants added yet."]

    notes: list[str] = []
    overdue = urgency_counts.get("OVERDUE", 0)
    due_today = urgency_counts.get("DUE_TODAY", 0)

    if overdue > 0:
        notes.append(f"{overdue} task(s) overdue and {due_today} due today.")
    elif due_today > 0:
        notes.append(f"{due_today} task(s) due today, none overdue.")
    else:
        notes.append("All care tasks are on schedule.")

    if care_logs:
        mean_h = health_stats["mean"]
        if mean_h >= 8.0:
            notes.append(
                f"Average plant health is good at {mean_h}/10 (std {health_stats['std']})."
            )
        elif mean_h >= 6.5:
            notes.append(
                f"Average plant health is okay at {mean_h}/10; keep an eye on weaker plants."
            )
        else:
            notes.append(
                f"Average plant health is low ({mean_h}/10); check watering and light levels."
            )

        watch_list = [
            s.plant_name
            for s in plant_summaries
            if s.avg_health_score < 6.5 or s.health_trend_slope <= -0.02
        ]
        if watch_list:
            notes.append("Check on: " + ", ".join(watch_list) + ".")

        notes.append(
            f"Total water logged: {total_water_liters:.2f} L across {len(care_logs)} entries."
        )
    else:
        notes.append("No care logs yet; due dates are based on acquisition dates.")

    return notes
