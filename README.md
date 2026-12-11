# Plant Care Scheduling and Record System

This is a Python backend I built to keep track of houseplants, clean up messy care logs, figure out when each plant needs water or fertilizer next, and export basic charts and stats. There is no frontend UI — everything runs through the terminal or by importing `PlantCareService` directly in Python.

## Folder layout

```text
.
├── main.py
├── requirements.txt
├── data/
│   ├── sample_plants.csv
│   ├── sample_care_logs.csv
│   └── plant_care_db.json
├── outputs/
│   ├── exported_plants.csv
│   ├── exported_care_logs.csv
│   ├── fleet_overview.png
│   └── health_and_moisture_trends.png
├── plant_care/
│   ├── __init__.py
│   ├── __main__.py
│   ├── models.py
│   ├── exceptions.py
│   ├── validation.py
│   ├── cleaning.py
│   ├── storage.py
│   ├── algorithms.py
│   ├── analytics.py
│   ├── reporting.py
│   └── service.py
└── tests/
    └── test_plant_care.py
```

Here is what each piece does:
- `main.py` handles command-line arguments and runs either the sample demo or the interactive menu.
- `plant_care/models.py` defines `Plant`, `CareLog`, `CareScheduleItem`, and `PlantHealthSummary`, along with the min/max bounds and season, light, and soil multipliers.
- `plant_care/exceptions.py` contains custom exceptions (`ValidationError`, `RecordNotFoundError`, `DuplicateRecordError`, `StorageError`, `DataImportError`) so failures give useful messages instead of raw tracebacks.
- `plant_care/validation.py` checks IDs, ISO dates, numeric bounds, and string choices, and runs the retry loop for interactive input.
- `plant_care/cleaning.py` cleans raw CSV imports (fixing mixed date formats, normalizing aliases like `shade` or `watered`, removing duplicates, filling missing fields, and clamping extreme values).
- `plant_care/storage.py` saves and loads `data/plant_care_db.json` using a temp file swap so writes don't leave half-written files, and handles CSV import/export.
- `plant_care/algorithms.py` calculates adaptive watering intervals, recommended water volume, priority scores, linear health trends, and watering adherence.
- `plant_care/analytics.py` computes summary stats (mean, median, standard deviation, min, max, total liters) with NumPy and Pandas and turns them into short status notes.
- `plant_care/reporting.py` formats the ASCII tables printed to the terminal and draws the PNG charts in `outputs/`.
- `plant_care/service.py` wraps all of these steps into `PlantCareService`.
- `tests/test_plant_care.py` holds the unit tests for normal, invalid, and boundary inputs.

## Dependencies and setup

The code was written and tested on Python 3.13.14. External packages are listed in `requirements.txt`:

- `numpy>=2.0.0`
- `pandas>=2.2.0`
- `matplotlib>=3.8.0`

Install them with:

```bash
pip install -r requirements.txt
```

## Running the project

### Demo mode (non-interactive)

If you want to see the whole pipeline run end-to-end without typing anything, run:

```bash
python main.py --mode demo --ref-date 2026-12-11
```

This loads the intentionally messy sample CSVs (`data/sample_plants.csv` and `data/sample_care_logs.csv`), cleans them, saves the JSON database, prints the inventory, logs, schedule, and analytics tables, and writes cleaned CSVs plus two PNG charts into `outputs/`.

You can also start it as a module or by running the package file directly:

```bash
python -m plant_care
python plant_care/__init__.py
```

Optional flags in `main.py`:
- `--mode` (`demo` or `interactive`, defaults to `demo`)
- `--db` (path to JSON database, defaults to `data/plant_care_db.json`)
- `--plants-csv` (defaults to `data/sample_plants.csv`)
- `--logs-csv` (defaults to `data/sample_care_logs.csv`)
- `--output-dir` (defaults to `outputs`)
- `--season` (`spring`, `summer`, `autumn`, or `winter`; if omitted, it guesses from the date)
- `--ref-date` (`YYYY-MM-DD`, defaults to `2026-12-11` so demo output stays repeatable)

### Interactive mode

To use the terminal menu to add plants, log watering/fertilizing events, check upcoming tasks, or export reports manually:

```bash
python main.py --mode interactive
```

## How the logic works

### Cleaning imported CSVs

Real spreadsheets rarely come in clean, so `plant_care/cleaning.py` assumes rows may have extra spaces, units attached to numbers (`45%`, `450 ml`), mixed date formats (`2026-11-15`, `04/07/2026`, `15-09-2026`, `"Dec 08, 2026"`), duplicate IDs, or missing values. Rows without valid IDs or pointing to nonexistent plants get dropped, missing numeric fields in care logs fall back to dataset medians (or `250 mL` for watering), and out-of-range numbers like `125%` moisture or `-2` watering days get clamped into valid bounds. Everything changed or dropped is counted in a `CleaningReport`.

### Adaptive scheduling and trends

Instead of using a fixed number of days for every plant year-round, `compute_adaptive_watering_interval` adjusts `base_watering_days` by:
1. Season (`spring: 0.90`, `summer: 0.75`, `autumn: 1.10`, `winter: 1.35`)
2. Sunlight (`low: 1.25`, `medium: 1.00`, `high: 0.80`)
3. Soil drainage (`sandy: 0.85`, `loamy: 1.00`, `peaty: 1.10`, `clay: 1.20`)
4. Soil moisture feedback via an exponentially weighted moving average (`alpha = 0.45`) over recent logs, capped at `+/-25%` so a single weird sensor reading does not throw off the schedule.

Recommended water volume (`mL`) scales from the pot's surface area (`pi * r^2`), soil type, and season, kept within `50` to `5000 mL`.

Each watering and fertilizing task is labeled `OVERDUE` (`< 0` days), `DUE_TODAY` (`0` days), `UPCOMING` (`1-2` days), or `SCHEDULED` (`> 2` days) and sorted by a priority score combining how late it is, the plant's latest health score, and its moisture gap. For analytics, `numpy.polyfit` fits a linear health slope (`points/day`) across logged dates, and watering adherence checks how many consecutive waterings happened within `+/-2` days of the plant's target interval.

### Input limits

Inputs passed directly through `PlantCareService` or the interactive menu are validated strictly in `plant_care/validation.py` rather than silently fixed:
- IDs (`plant_id`, `log_id`): 2 to 32 characters (`A-Z`, `0-9`, `-`, `_`)
- `base_watering_days`: `1` to `90` days
- `base_fertilizing_days`: `7` to `365` days
- `target_moisture_pct` and `soil_moisture_pct`: `0.0` to `100.0`
- `water_ml`: `0.0` to `20000.0` (must be `> 0` if `care_type` is `watering`)
- `health_score`: `1.0` to `10.0`
- `pot_diameter_cm`: `4.0` to `200.0`
- Dates: valid `YYYY-MM-DD` calendar dates, not in the future for `acquired_date` and `care_date`

## Project requirements checklist

1. **Variables, data types, and operators** — Typed constants, dataclasses, and arithmetic/comparison logic in `plant_care/models.py`, `plant_care/algorithms.py`, and `plant_care/analytics.py`.
2. **Conditionals and loops** — Urgency classification, batch cleaning loops, validation checks, and the interactive CLI menu loop.
3. **Functions and modular structure** — Split into focused modules (`models`, `exceptions`, `validation`, `cleaning`, `storage`, `algorithms`, `analytics`, `reporting`, `service`).
4. **Data structures and arrays** — Dicts, lists, tuples, NumPy 1D arrays, and Pandas DataFrames (`groupby` by species).
5. **Input collection and validation** — Field validators plus `prompt_validated_input` retry loop in `plant_care/validation.py`.
6. **File reading, writing, and dataset import** — JSON persistence and CSV import/export in `plant_care/storage.py`.
7. **Data cleaning and preprocessing** — Deduplication, date standardization, alias mapping, median imputation, and clamping in `plant_care/cleaning.py`.
8. **Statistical operations** — Mean, median, standard deviation, min, max, and cumulative liters in `plant_care/analytics.py`.
9. **Algorithms and computational methods** — EWMA moisture adjustment, priority scoring, OLS linear trend (`np.polyfit`), and adherence calculation in `plant_care/algorithms.py`.
10. **Error handling** — Custom `PlantCareError` subclasses in `plant_care/exceptions.py`, caught and printed cleanly in `main.py`.
11. **Tables and charts** — ASCII tables and Matplotlib PNG plots (`fleet_overview.png`, `health_and_moisture_trends.png`) in `plant_care/reporting.py`.
12. **Interpretation of results** — Per-plant status notes and overall takeaways generated in `plant_care/analytics.py`.
13. **Reusable code and comments** — `PlantCareService` API, docstrings, and comments explaining formulas and edge-case rules.
14. **Normal, invalid, and boundary tests** — Covered in `tests/test_plant_care.py`.
15. **Reproducible execution** — Pinned minimum packages in `requirements.txt` and deterministic `--ref-date` flag in `main.py`.

## Running the tests

Run all 10 unit tests with:

```bash
python -m unittest discover -s tests -v
```

Or run the test script directly:

```bash
python tests/test_plant_care.py
```
