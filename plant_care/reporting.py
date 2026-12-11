"""ASCII table formatting and matplotlib chart export."""

from datetime import date
from pathlib import Path
from typing import Sequence

import matplotlib

matplotlib.use("Agg")  # render without needing a display window
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from plant_care.analytics import FleetAnalytics
from plant_care.cleaning import CleaningReport
from plant_care.models import CareLog, CareScheduleItem, Plant


def format_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    """Build a padded ASCII table from headers and row values."""
    str_headers = [str(h) for h in headers]
    str_rows = [[str(cell) for cell in row] for row in rows]

    widths = [len(h) for h in str_headers]
    for row in str_rows:
        for idx, cell in enumerate(row):
            if idx < len(widths):
                widths[idx] = max(widths[idx], len(cell))

    def _fmt_row(values: Sequence[str]) -> str:
        padded = [val.ljust(widths[idx]) for idx, val in enumerate(values)]
        return "| " + " | ".join(padded) + " |"

    sep = "+-" + "-+-".join("-" * w for w in widths) + "-+"
    lines = [sep, _fmt_row(str_headers), sep]
    if str_rows:
        for row in str_rows:
            lines.append(_fmt_row(row))
    else:
        empty_msg = "(no records)".ljust(sum(widths) + 3 * (len(widths) - 1))
        lines.append(f"| {empty_msg} |")
    lines.append(sep)
    return "\n".join(lines)


def format_plants_table(plants: list[Plant]) -> str:
    headers = [
        "ID",
        "Name",
        "Species",
        "Sunlight",
        "Soil",
        "Water(d)",
        "Fert(d)",
        "Target(%)",
        "Pot(cm)",
    ]
    rows = [
        [
            p.plant_id,
            p.name,
            p.species,
            p.sunlight,
            p.soil_type,
            p.base_watering_days,
            p.base_fertilizing_days,
            f"{p.target_moisture_pct:.1f}",
            f"{p.pot_diameter_cm:.1f}",
        ]
        for p in plants
    ]
    return format_table(headers, rows)


def format_schedule_table(schedule_items: list[CareScheduleItem]) -> str:
    headers = [
        "ID",
        "Plant",
        "Task",
        "Last Done",
        "Int(d)",
        "Next Due",
        "Delta(d)",
        "Status",
        "Priority",
        "Rec(mL)",
    ]
    rows = [
        [
            item.plant_id,
            item.plant_name,
            item.care_type,
            item.last_care_date or "Never",
            item.adaptive_interval_days,
            item.next_due_date,
            f"{item.days_until_due:+d}",
            item.urgency_status,
            f"{item.priority_score:.1f}",
            f"{item.recommended_water_ml:.0f}" if item.recommended_water_ml > 0 else "-",
        ]
        for item in schedule_items
    ]
    return format_table(headers, rows)


def format_care_logs_table(care_logs: list[CareLog], limit: int = 20) -> str:
    headers = [
        "Log ID",
        "Plant ID",
        "Date",
        "Care Type",
        "Water(mL)",
        "Moisture(%)",
        "Health",
        "Notes",
    ]
    ordered = sorted(care_logs, key=lambda item: item.care_date, reverse=True)[:limit]
    rows = [
        [
            log.log_id,
            log.plant_id,
            log.care_date,
            log.care_type,
            f"{log.water_ml:.1f}",
            f"{log.soil_moisture_pct:.1f}",
            f"{log.health_score:.1f}",
            (log.notes[:28] + "...") if len(log.notes) > 31 else log.notes,
        ]
        for log in ordered
    ]
    return format_table(headers, rows)


def format_analytics_report(analytics: FleetAnalytics) -> str:
    lines: list[str] = []
    lines.append("Summary Statistics:")

    metric_rows = [
        [
            "Water Volume (mL)",
            analytics.water_ml_stats["mean"],
            analytics.water_ml_stats["median"],
            analytics.water_ml_stats["std"],
            analytics.water_ml_stats["min"],
            analytics.water_ml_stats["max"],
        ],
        [
            "Soil Moisture (%)",
            analytics.moisture_pct_stats["mean"],
            analytics.moisture_pct_stats["median"],
            analytics.moisture_pct_stats["std"],
            analytics.moisture_pct_stats["min"],
            analytics.moisture_pct_stats["max"],
        ],
        [
            "Health Score (1-10)",
            analytics.health_score_stats["mean"],
            analytics.health_score_stats["median"],
            analytics.health_score_stats["std"],
            analytics.health_score_stats["min"],
            analytics.health_score_stats["max"],
        ],
    ]
    lines.append(
        format_table(["Metric", "Mean", "Median", "Std Dev", "Min", "Max"], metric_rows)
    )

    lines.append("\nPer-Plant Breakdown:")
    plant_rows = [
        [
            s.plant_id,
            s.plant_name,
            s.total_logs,
            f"{s.total_water_ml:.0f}",
            f"{s.avg_moisture_pct:.1f}%",
            f"{s.avg_health_score:.2f}",
            f"{s.health_trend_slope:+.4f}",
            f"{s.adherence_rate_pct:.1f}%",
            s.interpretation,
        ]
        for s in analytics.plant_summaries
    ]
    lines.append(
        format_table(
            [
                "ID",
                "Name",
                "Logs",
                "Water(mL)",
                "Avg Moist",
                "Avg Health",
                "Slope/d",
                "Adherence",
                "Status Note",
            ],
            plant_rows,
        )
    )

    lines.append("\nTakeaways:")
    for idx, finding in enumerate(analytics.overall_interpretation, start=1):
        lines.append(f"  {idx}. {finding}")

    return "\n".join(lines)


def format_cleaning_report(title: str, report: CleaningReport) -> str:
    rows = [
        ["Rows Read", report.total_rows_read],
        ["Rows Kept", report.rows_kept],
        ["Duplicates Removed", report.duplicates_removed],
        ["Invalid Rows Dropped", report.rows_dropped_invalid],
        ["Missing Values Imputed", report.missing_values_imputed],
        ["Outliers Clamped", report.outliers_clamped],
        ["Dates Standardized", report.dates_standardized],
        ["Categories Normalized", report.categories_normalized],
    ]
    output = f"{title}\n" + format_table(["Cleaning Metric", "Count"], rows)
    if report.notes:
        notes_preview = "\n".join(f"  - {note}" for note in report.notes[:8])
        output += f"\nNotes:\n{notes_preview}"
    return output


def generate_care_charts(
    plants: list[Plant],
    care_logs: list[CareLog],
    schedule_items: list[CareScheduleItem],
    analytics: FleetAnalytics,
    output_dir: Path,
) -> list[Path]:
    """Save water-usage, urgency, and health/moisture trend charts as PNGs."""
    output_dir.mkdir(parents=True, exist_ok=True)
    generated_files: list[Path] = []

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    names = [s.plant_name for s in analytics.plant_summaries]
    water_totals = [s.total_water_ml for s in analytics.plant_summaries]
    if names:
        bars = ax1.bar(names, water_totals, color="#2e8b57", edgecolor="#1b4d3e")
        ax1.bar_label(bars, fmt="%.0f", padding=3, fontsize=8)
    ax1.set_title("Total Water Used by Plant")
    ax1.set_ylabel("Total Water (mL)")
    ax1.tick_params(axis="x", rotation=25)
    ax1.grid(axis="y", linestyle="--", alpha=0.4)

    urgency_labels = ["OVERDUE", "DUE_TODAY", "UPCOMING", "SCHEDULED"]
    urgency_vals = [analytics.urgency_counts.get(k, 0) for k in urgency_labels]
    urgency_colors = ["#d9534f", "#f0ad4e", "#5bc0de", "#5cb85c"]
    bars2 = ax2.bar(urgency_labels, urgency_vals, color=urgency_colors, edgecolor="#333333")
    ax2.bar_label(bars2, padding=3, fontsize=9)
    ax2.set_title("Schedule Status Counts")
    ax2.set_ylabel("Tasks")
    ax2.grid(axis="y", linestyle="--", alpha=0.4)

    fig.tight_layout()
    overview_path = output_dir / "fleet_overview.png"
    fig.savefig(overview_path, dpi=150)
    plt.close(fig)
    generated_files.append(overview_path)

    if care_logs and plants:
        fig2, (ax_h, ax_m) = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
        for plant in plants:
            p_logs = sorted(
                (log for log in care_logs if log.plant_id == plant.plant_id),
                key=lambda item: item.care_date,
            )
            if not p_logs:
                continue
            dates = [date.fromisoformat(log.care_date) for log in p_logs]
            healths = [log.health_score for log in p_logs]
            moistures = [log.soil_moisture_pct for log in p_logs]
            ax_h.plot(dates, healths, marker="o", linewidth=1.8, label=plant.name)
            ax_m.plot(dates, moistures, marker="s", linewidth=1.5, label=plant.name)

        ax_h.set_title("Plant Health Over Time")
        ax_h.set_ylabel("Health Score (1-10)")
        ax_h.set_ylim(0.5, 10.5)
        ax_h.legend(loc="best", fontsize=8, ncol=2)
        ax_h.grid(True, linestyle="--", alpha=0.4)

        ax_m.set_title("Soil Moisture Over Time")
        ax_m.set_ylabel("Soil Moisture (%)")
        ax_m.set_ylim(0, 105)
        ax_m.xaxis.set_major_locator(mdates.AutoDateLocator())
        ax_m.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d"))
        ax_m.tick_params(axis="x", rotation=30)
        ax_m.grid(True, linestyle="--", alpha=0.4)

        fig2.tight_layout()
        trends_path = output_dir / "health_and_moisture_trends.png"
        fig2.savefig(trends_path, dpi=150)
        plt.close(fig2)
        generated_files.append(trends_path)

    return generated_files
