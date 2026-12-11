"""CLI entry point for the Plant Care Scheduling and Record System."""

import argparse
import sys
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from plant_care.exceptions import PlantCareError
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
from plant_care.reporting import (
    format_analytics_report,
    format_care_logs_table,
    format_cleaning_report,
    format_plants_table,
    format_schedule_table,
)
from plant_care.service import PlantCareService
from plant_care.validation import (
    prompt_validated_input,
    validate_choice,
    validate_date_iso,
    validate_float_range,
    validate_identifier,
    validate_int_range,
    validate_non_empty_string,
)


def run_demo(
    db_path: Path,
    plants_csv: Path,
    logs_csv: Path,
    output_dir: Path,
    season: str | None,
    reference_date: date,
) -> None:
    """Run a full pass on the sample CSV datasets and save charts/exports."""
    service = PlantCareService(db_path=db_path)

    print("1. Importing and cleaning plant CSV...")
    plant_report = service.import_plants_csv(
        plants_csv, replace=True, reference_date=reference_date
    )
    print(format_cleaning_report("Plant Cleaning Summary", plant_report))

    print("\n2. Importing and cleaning care logs CSV...")
    log_report = service.import_care_logs_csv(
        logs_csv, replace=True, reference_date=reference_date
    )
    print(format_cleaning_report("Care Log Cleaning Summary", log_report))

    print("\n3. Plants:")
    print(format_plants_table(service.list_plants()))

    print("\n4. Recent Care Logs:")
    print(format_care_logs_table(service.list_care_logs(), limit=15))

    print(f"\n5. Care Schedule (as of {reference_date.isoformat()}):")
    schedule = service.get_schedule(reference_date=reference_date, season=season)
    print(format_schedule_table(schedule))

    print("\n6. Analytics:")
    analytics = service.get_analytics(reference_date=reference_date, season=season)
    print(format_analytics_report(analytics))

    print("\n7. Saving CSV exports and charts...")
    exported_plants, exported_logs = service.export_csv_bundle(output_dir)
    chart_paths = service.export_charts(
        output_dir=output_dir, reference_date=reference_date, season=season
    )
    print(f"  - {exported_plants}")
    print(f"  - {exported_logs}")
    for chart in chart_paths:
        print(f"  - {chart}")


def _interactive_add_plant(service: PlantCareService) -> None:
    print("\n-- Add Plant --")
    plant_id = prompt_validated_input(
        "Plant ID (e.g. PLT-06)", lambda v: validate_identifier(v, "plant_id")
    )
    name = prompt_validated_input(
        "Name", lambda v: validate_non_empty_string(v, "name", max_len=60)
    )
    species = prompt_validated_input(
        "Species", lambda v: validate_non_empty_string(v, "species", max_len=80)
    )
    sunlight = prompt_validated_input(
        f"Sunlight ({'/'.join(VALID_SUNLIGHT_LEVELS)})",
        lambda v: validate_choice(v, "sunlight", VALID_SUNLIGHT_LEVELS),
        default="medium",
    )
    soil_type = prompt_validated_input(
        f"Soil ({'/'.join(VALID_SOIL_TYPES)})",
        lambda v: validate_choice(v, "soil_type", VALID_SOIL_TYPES),
        default="loamy",
    )
    water_days = prompt_validated_input(
        f"Water every N days ({MIN_WATERING_INTERVAL_DAYS}-{MAX_WATERING_INTERVAL_DAYS})",
        lambda v: validate_int_range(
            v, "base_watering_days", MIN_WATERING_INTERVAL_DAYS, MAX_WATERING_INTERVAL_DAYS
        ),
        default="7",
    )
    fert_days = prompt_validated_input(
        f"Fertilize every N days ({MIN_FERTILIZING_INTERVAL_DAYS}-{MAX_FERTILIZING_INTERVAL_DAYS})",
        lambda v: validate_int_range(
            v,
            "base_fertilizing_days",
            MIN_FERTILIZING_INTERVAL_DAYS,
            MAX_FERTILIZING_INTERVAL_DAYS,
        ),
        default="30",
    )
    target_moisture = prompt_validated_input(
        f"Target moisture % ({MIN_MOISTURE_PCT}-{MAX_MOISTURE_PCT})",
        lambda v: validate_float_range(
            v, "target_moisture_pct", MIN_MOISTURE_PCT, MAX_MOISTURE_PCT
        ),
        default="50",
    )
    pot_cm = prompt_validated_input(
        "Pot diameter in cm (4-200)",
        lambda v: validate_float_range(v, "pot_diameter_cm", 4.0, 200.0),
        default="15",
    )
    acquired_date = prompt_validated_input(
        "Acquired date (YYYY-MM-DD)",
        lambda v: validate_date_iso(v, "acquired_date", allow_future=False),
        default=date.today().isoformat(),
    )
    notes = input("Notes (optional): ").strip()

    created = service.add_plant(
        Plant(
            plant_id=plant_id,
            name=name,
            species=species,
            sunlight=sunlight,
            soil_type=soil_type,
            base_watering_days=water_days,
            base_fertilizing_days=fert_days,
            target_moisture_pct=target_moisture,
            pot_diameter_cm=pot_cm,
            acquired_date=acquired_date,
            notes=notes,
        )
    )
    print(f"Saved '{created.name}' ({created.plant_id}).")


def _interactive_log_care(service: PlantCareService) -> None:
    print("\n-- Log Care Event --")
    plant_id = prompt_validated_input(
        "Plant ID", lambda v: validate_identifier(v, "plant_id")
    )
    service.get_plant(plant_id)

    care_date = prompt_validated_input(
        "Date (YYYY-MM-DD)",
        lambda v: validate_date_iso(v, "care_date", allow_future=False),
        default=date.today().isoformat(),
    )
    care_type = prompt_validated_input(
        f"Care type ({'/'.join(VALID_CARE_TYPES)})",
        lambda v: validate_choice(v, "care_type", VALID_CARE_TYPES),
        default="watering",
    )
    water_ml = prompt_validated_input(
        f"Water in mL ({MIN_WATER_ML}-{MAX_WATER_ML})",
        lambda v: validate_float_range(v, "water_ml", MIN_WATER_ML, MAX_WATER_ML),
        default="250" if care_type == "watering" else "0",
    )
    moisture = prompt_validated_input(
        f"Soil moisture % ({MIN_MOISTURE_PCT}-{MAX_MOISTURE_PCT})",
        lambda v: validate_float_range(
            v, "soil_moisture_pct", MIN_MOISTURE_PCT, MAX_MOISTURE_PCT
        ),
        default="50",
    )
    health = prompt_validated_input(
        f"Health score ({MIN_HEALTH_SCORE}-{MAX_HEALTH_SCORE})",
        lambda v: validate_float_range(
            v, "health_score", MIN_HEALTH_SCORE, MAX_HEALTH_SCORE
        ),
        default="8.5",
    )
    notes = input("Notes (optional): ").strip()

    saved = service.add_care_log(
        CareLog(
            log_id=service.next_log_id(),
            plant_id=plant_id,
            care_date=care_date,
            care_type=care_type,
            water_ml=water_ml,
            soil_moisture_pct=moisture,
            health_score=health,
            notes=notes,
        )
    )
    print(f"Added {saved.log_id} for {saved.plant_id}.")


def run_interactive(db_path: Path, output_dir: Path) -> None:
    service = PlantCareService(db_path=db_path)
    menu = (
        "\nPlant Care Menu\n"
        "1. List plants\n"
        "2. Add plant\n"
        "3. Log care event\n"
        "4. View schedule\n"
        "5. View care logs\n"
        "6. View analytics\n"
        "7. Export CSVs and charts\n"
        "8. Load sample CSVs\n"
        "0. Quit\n"
    )

    while True:
        print(menu)
        choice = input("Choice (0-8): ").strip()
        try:
            if choice == "1":
                print(format_plants_table(service.list_plants()))
            elif choice == "2":
                _interactive_add_plant(service)
            elif choice == "3":
                _interactive_log_care(service)
            elif choice == "4":
                season_in = input(
                    f"Season ({'/'.join(VALID_SEASONS)}, enter for auto): "
                ).strip()
                print(format_schedule_table(service.get_schedule(season=season_in or None)))
            elif choice == "5":
                print(format_care_logs_table(service.list_care_logs()))
            elif choice == "6":
                print(format_analytics_report(service.get_analytics()))
            elif choice == "7":
                charts = service.export_charts(output_dir=output_dir)
                p_csv, l_csv = service.export_csv_bundle(output_dir)
                print(f"Saved: {p_csv}, {l_csv}")
                for chart in charts:
                    print(f"Saved: {chart}")
            elif choice == "8":
                r1 = service.import_plants_csv(
                    PROJECT_ROOT / "data" / "sample_plants.csv", replace=True
                )
                r2 = service.import_care_logs_csv(
                    PROJECT_ROOT / "data" / "sample_care_logs.csv", replace=True
                )
                print(format_cleaning_report("Plant Cleaning", r1))
                print(format_cleaning_report("Log Cleaning", r2))
            elif choice == "0":
                break
            else:
                print("Enter a number from 0 to 8.")
        except PlantCareError as exc:
            print(f"Error: {exc}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Plant Care Scheduling and Record System")
    parser.add_argument(
        "--mode",
        choices=("demo", "interactive"),
        default="demo",
        help="demo runs the sample pipeline; interactive opens the CLI menu.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=PROJECT_ROOT / "data" / "plant_care_db.json",
    )
    parser.add_argument(
        "--plants-csv",
        type=Path,
        default=PROJECT_ROOT / "data" / "sample_plants.csv",
    )
    parser.add_argument(
        "--logs-csv",
        type=Path,
        default=PROJECT_ROOT / "data" / "sample_care_logs.csv",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "outputs",
    )
    parser.add_argument("--season", choices=VALID_SEASONS, default=None)
    parser.add_argument("--ref-date", type=str, default="2026-12-11")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.mode == "interactive":
        run_interactive(db_path=args.db, output_dir=args.output_dir)
    else:
        ref = date.fromisoformat(
            validate_date_iso(args.ref_date, "ref_date", allow_future=True)
        )
        run_demo(
            db_path=args.db,
            plants_csv=args.plants_csv,
            logs_csv=args.logs_csv,
            output_dir=args.output_dir,
            season=args.season,
            reference_date=ref,
        )


if __name__ == "__main__":
    main()
