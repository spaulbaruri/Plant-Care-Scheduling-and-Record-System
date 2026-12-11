"""Main backend service coordinating storage, cleaning, scheduling, and reports."""

from datetime import date
from pathlib import Path

from plant_care.algorithms import generate_care_schedule
from plant_care.analytics import FleetAnalytics, analyze_care_records
from plant_care.cleaning import (
    CleaningReport,
    clean_care_log_records,
    clean_plant_records,
)
from plant_care.exceptions import DuplicateRecordError, RecordNotFoundError
from plant_care.models import CareLog, CareScheduleItem, Plant
from plant_care.reporting import generate_care_charts
from plant_care.storage import (
    export_care_logs_csv,
    export_plants_csv,
    load_database,
    read_csv_rows,
    save_database,
)
from plant_care.validation import validate_care_log, validate_plant, validate_season


class PlantCareService:
    """Manages plant inventory, care history, schedules, and exports."""

    def __init__(self, db_path: Path | str = Path("data/plant_care_db.json")) -> None:
        self.db_path = Path(db_path)
        self._plants: dict[str, Plant] = {}
        self._care_logs: dict[str, CareLog] = {}
        self.reload()

    def reload(self) -> None:
        plants, logs = load_database(self.db_path)
        self._plants = {p.plant_id: p for p in plants}
        self._care_logs = {log.log_id: log for log in logs}

    def save(self) -> None:
        save_database(
            self.db_path,
            list(self._plants.values()),
            list(self._care_logs.values()),
        )

    def list_plants(self) -> list[Plant]:
        return sorted(self._plants.values(), key=lambda p: p.plant_id)

    def list_care_logs(self, plant_id: str | None = None) -> list[CareLog]:
        logs = list(self._care_logs.values())
        if plant_id is not None:
            pid = plant_id.strip().upper()
            if pid not in self._plants:
                raise RecordNotFoundError("Plant", pid)
            logs = [log for log in logs if log.plant_id == pid]
        return sorted(logs, key=lambda item: (item.care_date, item.log_id))

    def get_plant(self, plant_id: str) -> Plant:
        pid = plant_id.strip().upper()
        if pid not in self._plants:
            raise RecordNotFoundError("Plant", pid)
        return self._plants[pid]

    def add_plant(self, plant: Plant, reference_date: date | None = None) -> Plant:
        validated = validate_plant(plant, reference_date=reference_date)
        if validated.plant_id in self._plants:
            raise DuplicateRecordError("Plant", validated.plant_id)
        self._plants[validated.plant_id] = validated
        self.save()
        return validated

    def remove_plant(self, plant_id: str) -> int:
        """Delete a plant and its logs, returning how many logs were removed."""
        pid = plant_id.strip().upper()
        if pid not in self._plants:
            raise RecordNotFoundError("Plant", pid)
        del self._plants[pid]
        to_remove = [lid for lid, log in self._care_logs.items() if log.plant_id == pid]
        for lid in to_remove:
            del self._care_logs[lid]
        self.save()
        return len(to_remove)

    def add_care_log(self, log: CareLog, reference_date: date | None = None) -> CareLog:
        validated = validate_care_log(log, reference_date=reference_date)
        if validated.plant_id not in self._plants:
            raise RecordNotFoundError("Plant", validated.plant_id)
        if validated.log_id in self._care_logs:
            raise DuplicateRecordError("CareLog", validated.log_id)
        self._care_logs[validated.log_id] = validated
        self.save()
        return validated

    def next_log_id(self) -> str:
        idx = len(self._care_logs) + 1
        while f"LOG-{idx:04d}" in self._care_logs:
            idx += 1
        return f"LOG-{idx:04d}"

    def import_plants_csv(
        self,
        csv_path: Path | str,
        replace: bool = False,
        reference_date: date | None = None,
    ) -> CleaningReport:
        raw_rows = read_csv_rows(Path(csv_path))
        cleaned, report = clean_plant_records(raw_rows, reference_date=reference_date)
        if replace:
            self._plants.clear()
            self._care_logs.clear()
        for plant in cleaned:
            self._plants[plant.plant_id] = plant
        self.save()
        return report

    def import_care_logs_csv(
        self,
        csv_path: Path | str,
        replace: bool = False,
        reference_date: date | None = None,
    ) -> CleaningReport:
        raw_rows = read_csv_rows(Path(csv_path))
        cleaned, report = clean_care_log_records(
            raw_rows,
            valid_plant_ids=set(self._plants.keys()),
            reference_date=reference_date,
        )
        if replace:
            self._care_logs.clear()
        for log in cleaned:
            self._care_logs[log.log_id] = log
        self.save()
        return report

    def export_csv_bundle(self, export_dir: Path | str) -> tuple[Path, Path]:
        target = Path(export_dir)
        plants_csv = target / "exported_plants.csv"
        logs_csv = target / "exported_care_logs.csv"
        export_plants_csv(plants_csv, self.list_plants())
        export_care_logs_csv(logs_csv, self.list_care_logs())
        return plants_csv, logs_csv

    def get_schedule(
        self,
        reference_date: date | None = None,
        season: str | None = None,
    ) -> list[CareScheduleItem]:
        validated_season = validate_season(season) if season is not None else None
        return generate_care_schedule(
            self.list_plants(),
            self.list_care_logs(),
            reference_date=reference_date,
            season=validated_season,
        )

    def get_analytics(
        self,
        reference_date: date | None = None,
        season: str | None = None,
    ) -> FleetAnalytics:
        schedule = self.get_schedule(reference_date=reference_date, season=season)
        return analyze_care_records(
            self.list_plants(),
            self.list_care_logs(),
            schedule,
        )

    def export_charts(
        self,
        output_dir: Path | str = Path("outputs"),
        reference_date: date | None = None,
        season: str | None = None,
    ) -> list[Path]:
        schedule = self.get_schedule(reference_date=reference_date, season=season)
        analytics = analyze_care_records(
            self.list_plants(),
            self.list_care_logs(),
            schedule,
        )
        return generate_care_charts(
            self.list_plants(),
            self.list_care_logs(),
            schedule,
            analytics,
            Path(output_dir),
        )
