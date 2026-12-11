"""Tests for validation, cleaning, scheduling, analytics, and storage."""

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from plant_care.algorithms import (
    classify_urgency,
    compute_adaptive_watering_interval,
    compute_ewma,
    compute_health_trend_slope,
    compute_watering_adherence_pct,
    generate_care_schedule,
)
from plant_care.cleaning import clean_care_log_records, clean_plant_records
from plant_care.exceptions import (
    DataImportError,
    DuplicateRecordError,
    RecordNotFoundError,
    ValidationError,
)
from plant_care.models import (
    MAX_HEALTH_SCORE,
    MAX_MOISTURE_PCT,
    MAX_WATERING_INTERVAL_DAYS,
    MIN_HEALTH_SCORE,
    MIN_MOISTURE_PCT,
    MIN_WATERING_INTERVAL_DAYS,
    CareLog,
    Plant,
)
from plant_care.service import PlantCareService
from plant_care.validation import (
    prompt_validated_input,
    validate_care_log,
    validate_date_iso,
    validate_float_range,
    validate_identifier,
    validate_int_range,
    validate_plant,
)

REF_DATE = date(2026, 12, 11)


class TestValidation(unittest.TestCase):
    def test_normal_plant_and_log_validation(self) -> None:
        plant = validate_plant(
            Plant(
                plant_id="plt-10",
                name="  fern  ",
                species="Nephrolepis exaltata",
                sunlight="LOW",
                soil_type="Peaty",
                base_watering_days=5,
                base_fertilizing_days=30,
                target_moisture_pct=65.0,
                pot_diameter_cm=16.0,
                acquired_date="2026-10-01",
            ),
            reference_date=REF_DATE,
        )
        self.assertEqual(plant.plant_id, "PLT-10")
        self.assertEqual(plant.sunlight, "low")
        self.assertEqual(plant.soil_type, "peaty")

        log = validate_care_log(
            CareLog(
                log_id="log-01",
                plant_id="plt-10",
                care_date="2026-12-10",
                care_type="WATERING",
                water_ml=300.0,
                soil_moisture_pct=60.0,
                health_score=9.0,
            ),
            reference_date=REF_DATE,
        )
        self.assertEqual(log.log_id, "LOG-01")
        self.assertEqual(log.care_type, "watering")

    def test_boundary_values_accepted(self) -> None:
        self.assertEqual(
            validate_int_range(
                MIN_WATERING_INTERVAL_DAYS,
                "days",
                MIN_WATERING_INTERVAL_DAYS,
                MAX_WATERING_INTERVAL_DAYS,
            ),
            MIN_WATERING_INTERVAL_DAYS,
        )
        self.assertEqual(
            validate_int_range(
                MAX_WATERING_INTERVAL_DAYS,
                "days",
                MIN_WATERING_INTERVAL_DAYS,
                MAX_WATERING_INTERVAL_DAYS,
            ),
            MAX_WATERING_INTERVAL_DAYS,
        )
        self.assertEqual(
            validate_float_range(MIN_MOISTURE_PCT, "moisture", MIN_MOISTURE_PCT, MAX_MOISTURE_PCT),
            0.0,
        )
        self.assertEqual(
            validate_float_range(MAX_MOISTURE_PCT, "moisture", MIN_MOISTURE_PCT, MAX_MOISTURE_PCT),
            100.0,
        )
        self.assertEqual(
            validate_float_range(MIN_HEALTH_SCORE, "health", MIN_HEALTH_SCORE, MAX_HEALTH_SCORE),
            1.0,
        )
        self.assertEqual(
            validate_float_range(MAX_HEALTH_SCORE, "health", MIN_HEALTH_SCORE, MAX_HEALTH_SCORE),
            10.0,
        )
        self.assertEqual(
            validate_date_iso("2026-12-11", "acquired_date", allow_future=False, reference_date=REF_DATE),
            "2026-12-11",
        )

    def test_invalid_inputs_raise_validation_error(self) -> None:
        with self.assertRaises(ValidationError):
            validate_int_range(0, "base_watering_days", 1, 90)
        with self.assertRaises(ValidationError):
            validate_int_range(91, "base_watering_days", 1, 90)
        with self.assertRaises(ValidationError):
            validate_int_range(True, "base_watering_days", 1, 90)
        with self.assertRaises(ValidationError):
            validate_float_range(-0.1, "soil_moisture_pct", 0.0, 100.0)
        with self.assertRaises(ValidationError):
            validate_float_range(float("nan"), "soil_moisture_pct", 0.0, 100.0)

        with self.assertRaises(ValidationError):
            validate_identifier("A", "plant_id")
        with self.assertRaises(ValidationError):
            validate_identifier("BAD ID!", "plant_id")
        with self.assertRaises(ValidationError):
            validate_date_iso("2026-02-30", "care_date")
        with self.assertRaises(ValidationError):
            validate_date_iso("2026-12-12", "care_date", allow_future=False, reference_date=REF_DATE)

        with self.assertRaises(ValidationError):
            validate_care_log(
                CareLog(
                    log_id="LOG-02",
                    plant_id="PLT-01",
                    care_date="2026-12-10",
                    care_type="watering",
                    water_ml=0.0,
                    soil_moisture_pct=50.0,
                    health_score=8.0,
                ),
                reference_date=REF_DATE,
            )

    def test_prompt_validated_input_retries_until_valid(self) -> None:
        inputs = iter(["invalid", "200", "15"])
        errors: list[str] = []
        result = prompt_validated_input(
            "Enter days",
            lambda v: validate_int_range(v, "days", 1, 90),
            input_fn=lambda _p: next(inputs),
            output_fn=errors.append,
        )
        self.assertEqual(result, 15)
        self.assertEqual(len(errors), 2)


class TestCleaningAndPreprocessing(unittest.TestCase):
    def test_dirty_plant_and_log_cleaning(self) -> None:
        raw_plants = [
            {
                "plant_id": " plt-01 ",
                "name": "  peace lily ",
                "species": "",
                "sunlight": "BRIGHT",
                "soil_type": "cactus",
                "base_watering_days": "-5",
                "base_fertilizing_days": "NA",
                "target_moisture_pct": "140%",
                "pot_diameter_cm": "18 cm",
                "acquired_date": "25/11/2026",
                "notes": "  needs misting  ",
            },
            {
                "plant_id": "PLT-01",
                "name": "Duplicate",
                "species": "Dup",
            },
            {
                "plant_id": "",
                "name": "Missing ID",
                "species": "Unknown",
            },
        ]
        plants, p_report = clean_plant_records(raw_plants, reference_date=REF_DATE)
        self.assertEqual(len(plants), 1)
        self.assertEqual(p_report.duplicates_removed, 1)
        self.assertEqual(p_report.rows_dropped_invalid, 1)
        self.assertEqual(plants[0].sunlight, "high")
        self.assertEqual(plants[0].soil_type, "sandy")
        self.assertEqual(plants[0].base_watering_days, MIN_WATERING_INTERVAL_DAYS)
        self.assertEqual(plants[0].target_moisture_pct, MAX_MOISTURE_PCT)
        self.assertEqual(plants[0].acquired_date, "2026-11-25")

        raw_logs = [
            {
                "log_id": "log-1",
                "plant_id": "PLT-01",
                "care_date": "Dec 01, 2026",
                "care_type": "watered",
                "water_ml": "NA",
                "soil_moisture_pct": "120",
                "health_score": "15",
            },
            {
                "log_id": "LOG-2",
                "plant_id": "PLT-999",
                "care_date": "2026-12-02",
                "care_type": "watering",
                "water_ml": "200",
            },
        ]
        logs, l_report = clean_care_log_records(
            raw_logs, valid_plant_ids={"PLT-01"}, reference_date=REF_DATE
        )
        self.assertEqual(len(logs), 1)
        self.assertEqual(l_report.rows_dropped_invalid, 1)
        self.assertEqual(logs[0].care_type, "watering")
        self.assertEqual(logs[0].water_ml, 250.0)
        self.assertEqual(logs[0].soil_moisture_pct, 100.0)
        self.assertEqual(logs[0].health_score, 10.0)


class TestAlgorithmsAndAnalytics(unittest.TestCase):
    def test_ewma_and_adaptive_interval(self) -> None:
        self.assertIsNone(compute_ewma([]))
        ewma = compute_ewma([40.0, 50.0, 60.0], alpha=0.5)
        self.assertAlmostEqual(ewma, 52.5, places=2)

        plant = Plant(
            plant_id="PLT-01",
            name="Basil",
            species="Ocimum basilicum",
            sunlight="high",
            soil_type="sandy",
            base_watering_days=4,
            target_moisture_pct=60.0,
        )
        dry_logs = [
            CareLog("L1", "PLT-01", "2026-12-01", "watering", 200, 30.0, 7.5),
            CareLog("L2", "PLT-01", "2026-12-03", "watering", 200, 28.0, 7.2),
        ]
        summer_int = compute_adaptive_watering_interval(
            plant, dry_logs, season="summer", reference_date=REF_DATE
        )
        winter_int = compute_adaptive_watering_interval(
            plant, dry_logs, season="winter", reference_date=REF_DATE
        )
        self.assertGreaterEqual(summer_int, MIN_WATERING_INTERVAL_DAYS)
        self.assertLess(summer_int, winter_int)

    def test_urgency_boundaries(self) -> None:
        self.assertEqual(classify_urgency(-1), "OVERDUE")
        self.assertEqual(classify_urgency(0), "DUE_TODAY")
        self.assertEqual(classify_urgency(1), "UPCOMING")
        self.assertEqual(classify_urgency(2), "UPCOMING")
        self.assertEqual(classify_urgency(3), "SCHEDULED")

    def test_health_trend_and_adherence(self) -> None:
        plant = Plant("PLT-01", "Test", "Species", base_watering_days=7)
        logs = [
            CareLog("L1", "PLT-01", "2026-11-01", "watering", 200, 50.0, 6.0),
            CareLog("L2", "PLT-01", "2026-11-08", "watering", 200, 52.0, 7.0),
            CareLog("L3", "PLT-01", "2026-11-16", "watering", 200, 55.0, 8.0),
        ]
        slope = compute_health_trend_slope(logs)
        self.assertGreater(slope, 0.0)
        self.assertEqual(compute_watering_adherence_pct(plant, logs), 100.0)

        self.assertEqual(compute_health_trend_slope([]), 0.0)
        self.assertEqual(compute_health_trend_slope([logs[0]]), 0.0)
        self.assertEqual(compute_watering_adherence_pct(plant, []), 100.0)

    def test_schedule_priority_ordering(self) -> None:
        p1 = Plant("PLT-01", "Overdue Plant", "Spec A", base_watering_days=3, acquired_date="2026-11-01")
        p2 = Plant("PLT-02", "Fresh Plant", "Spec B", base_watering_days=14, acquired_date="2026-12-10")
        schedule = generate_care_schedule([p1, p2], [], reference_date=REF_DATE, season="autumn")
        self.assertEqual(schedule[0].plant_id, "PLT-01")
        self.assertEqual(schedule[0].urgency_status, "OVERDUE")


class TestServiceAndPersistence(unittest.TestCase):
    def test_crud_persistence_and_error_handling(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            db_path = tmp / "db.json"
            service = PlantCareService(db_path=db_path)

            service.add_plant(
                Plant(
                    plant_id="PLT-A1",
                    name="Monstera",
                    species="Monstera deliciosa",
                    acquired_date="2026-10-01",
                ),
                reference_date=REF_DATE,
            )

            with self.assertRaises(DuplicateRecordError):
                service.add_plant(
                    Plant(
                        plant_id="PLT-A1",
                        name="Monstera Dup",
                        species="Monstera deliciosa",
                        acquired_date="2026-10-01",
                    ),
                    reference_date=REF_DATE,
                )

            with self.assertRaises(RecordNotFoundError):
                service.get_plant("PLT-MISSING")

            service.add_care_log(
                CareLog(
                    log_id="LOG-0001",
                    plant_id="PLT-A1",
                    care_date="2026-12-08",
                    care_type="watering",
                    water_ml=350.0,
                    soil_moisture_pct=52.0,
                    health_score=9.0,
                ),
                reference_date=REF_DATE,
            )

            reloaded = PlantCareService(db_path=db_path)
            self.assertEqual(len(reloaded.list_plants()), 1)
            self.assertEqual(len(reloaded.list_care_logs("PLT-A1")), 1)

            analytics = reloaded.get_analytics(reference_date=REF_DATE)
            self.assertEqual(analytics.total_plants, 1)
            self.assertEqual(analytics.total_care_logs, 1)
            charts = reloaded.export_charts(output_dir=tmp / "charts", reference_date=REF_DATE)
            self.assertTrue(all(chart.exists() and chart.stat().st_size > 0 for chart in charts))

            with self.assertRaises(DataImportError):
                reloaded.import_plants_csv(tmp / "nonexistent.csv")

            removed_logs = reloaded.remove_plant("PLT-A1")
            self.assertEqual(removed_logs, 1)
            self.assertEqual(len(reloaded.list_plants()), 0)


if __name__ == "__main__":
    unittest.main()
