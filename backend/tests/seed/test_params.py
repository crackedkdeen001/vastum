"""DA-SYN parameter files: the loader for item_parameters.csv and region_drivers.csv."""
import csv
from datetime import date
from pathlib import Path

import pytest

from app.seed.params import (
    DEPARTMENTS,
    DRIVER_GROUPS,
    PHASES,
    ParamError,
    load_drivers,
    load_items,
    load_params,
)

PARAMS_DIR = Path(__file__).resolve().parents[2] / "app" / "seed" / "params"


def _rows(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def _write(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> Path:
    fieldnames = fieldnames or list(rows[0])
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return path


@pytest.fixture
def item_rows() -> list[dict]:
    return _rows(PARAMS_DIR / "item_parameters.csv")


@pytest.fixture
def driver_rows() -> list[dict]:
    return _rows(PARAMS_DIR / "region_drivers.csv")


def test_be_seed_01_placeholder_items_span_40_to_60_items_and_every_category():
    # Arrange / Act
    items = load_items(PARAMS_DIR / "item_parameters.csv")

    # Assert
    assert 40 <= len(items) <= 60
    assert {i.category for i in items} == {"drug", "consumable", "reagent", "equipment", "other"}
    assert {i.driver_group for i in items} == set(DRIVER_GROUPS)
    assert len({i.code for i in items}) == len(items)


def test_da_syn_01_unit_cost_is_converted_to_integer_kobo(item_rows, tmp_path):
    # Arrange
    item_rows[0]["unit_cost_ngn"] = "150.25"
    path = _write(tmp_path / "items.csv", item_rows)

    # Act
    items = load_items(path)

    # Assert
    assert items[0].unit_cost_kobo == 15_025
    assert isinstance(items[0].unit_cost_kobo, int)


def test_da_syn_02_usage_is_read_per_department_and_home_department_is_derived():
    # Arrange / Act
    items = {i.code: i for i in load_items(PARAMS_DIR / "item_parameters.csv")}

    # Assert
    assert set(items["GEN-GLOV"].usage) == set(DEPARTMENTS)
    assert items["GEN-GLOV"].usage["Emergency"] == 400
    # Used by one department only -> stocked there; used by several -> central Pharmacy.
    assert items["THR-PROP"].home_department == "Theatre"
    assert items["GEN-CORD"].home_department == "Maternity"
    assert items["GEN-GLOV"].home_department == "Pharmacy"


def test_da_syn_03_placeholder_drivers_cover_2018_q1_to_2024_q4_with_2019_mean_1():
    # Arrange / Act
    drivers = load_drivers(PARAMS_DIR / "region_drivers.csv")

    # Assert
    assert drivers.first_quarter == (2018, 1)
    assert drivers.last_quarter == (2024, 4)
    assert len(drivers.quarters) == 28
    for group in DRIVER_GROUPS:
        mean_2019 = sum(drivers.index(group, date(2019, m, 1)) for m in (1, 4, 7, 10)) / 4
        assert mean_2019 == pytest.approx(1.0)
    assert {q.phase for q in drivers.quarters.values()} == set(PHASES)


def test_da_syn_03_drivers_are_rescaled_so_2019_mean_is_1(driver_rows, tmp_path):
    # Arrange: raw figures (e.g. a percentage), not yet indexed
    for row in driver_rows:
        row["respiratory"] = str(float(row["respiratory"]) * 12.5)
    path = _write(tmp_path / "drivers.csv", driver_rows)

    # Act
    drivers = load_drivers(path)

    # Assert
    mean_2019 = sum(drivers.index("respiratory", date(2019, m, 1)) for m in (1, 4, 7, 10)) / 4
    assert mean_2019 == pytest.approx(1.0)
    assert drivers.index("respiratory", date(2020, 5, 1)) == pytest.approx(2.30 / 1.0, rel=0.01)


def test_da_syn_drivers_phase_lookup_by_date():
    # Arrange
    drivers = load_drivers(PARAMS_DIR / "region_drivers.csv")

    # Act / Assert
    assert drivers.phase(date(2019, 12, 31)) == "Pre-Pandemic"
    assert drivers.phase(date(2020, 5, 1)) == "Acute Pandemic"
    assert drivers.phase(date(2022, 1, 1)) == "Recovery"
    assert drivers.phase(date(2024, 12, 31)) == "Post-Pandemic"


def test_da_syn_items_missing_column_gives_clear_error(item_rows, tmp_path):
    # Arrange
    fields = [f for f in item_rows[0] if f not in ("usage_theatre", "pack_size")]
    path = _write(tmp_path / "items.csv", item_rows, fields)

    # Act
    with pytest.raises(ParamError) as exc:
        load_items(path)

    # Assert
    message = str(exc.value)
    assert "items.csv" in message
    assert "pack_size" in message and "usage_theatre" in message


def test_da_syn_items_bad_category_names_row_and_column(item_rows, tmp_path):
    # Arrange
    item_rows[2]["category"] = "medicine"
    path = _write(tmp_path / "items.csv", item_rows)

    # Act
    with pytest.raises(ParamError) as exc:
        load_items(path)

    # Assert
    message = str(exc.value)
    assert "row 4" in message  # header is row 1, so the third data row is row 4
    assert "category" in message and "medicine" in message


def test_da_syn_items_non_numeric_value_names_row_and_column(item_rows, tmp_path):
    # Arrange
    item_rows[0]["usage_emergency"] = "lots"
    path = _write(tmp_path / "items.csv", item_rows)

    # Act
    with pytest.raises(ParamError) as exc:
        load_items(path)

    # Assert
    assert "row 2" in str(exc.value) and "usage_emergency" in str(exc.value)


@pytest.mark.parametrize(("category", "shelf_life"), [
    ("drug", ""),        # drugs need an expiry date (BE-RULE-05)
    ("drug", "90"),      # DA-SYN-06: drugs 180-730
    ("drug", "1000"),
    ("consumable", "365"),  # consumables 1,095+
    ("reagent", "30"),   # reagents 90-365
    ("reagent", "400"),
])
def test_da_syn_06_shelf_life_outside_category_range_is_refused(item_rows, tmp_path, category,
                                                                  shelf_life):
    # Arrange
    item_rows[0]["category"] = category
    item_rows[0]["shelf_life_days"] = shelf_life
    path = _write(tmp_path / "items.csv", item_rows)

    # Act / Assert
    with pytest.raises(ParamError, match="shelf_life_days"):
        load_items(path)


def test_da_syn_04_usage_noise_outside_15_to_30_percent_is_refused(item_rows, tmp_path):
    # Arrange
    item_rows[0]["usage_cv"] = "0.5"
    path = _write(tmp_path / "items.csv", item_rows)

    # Act / Assert
    with pytest.raises(ParamError, match="usage_cv"):
        load_items(path)


def test_da_syn_items_duplicate_code_is_refused(item_rows, tmp_path):
    # Arrange
    item_rows[1]["item_code"] = item_rows[0]["item_code"]
    path = _write(tmp_path / "items.csv", item_rows)

    # Act / Assert
    with pytest.raises(ParamError, match="duplicate"):
        load_items(path)


def test_da_syn_items_without_any_usage_are_refused(item_rows, tmp_path):
    # Arrange
    for dept in ("emergency", "pharmacy", "theatre", "maternity", "male_ward"):
        item_rows[0][f"usage_{dept}"] = "0"
    path = _write(tmp_path / "items.csv", item_rows)

    # Act / Assert
    with pytest.raises(ParamError, match="usage"):
        load_items(path)


def test_da_syn_drivers_bad_phase_is_refused(driver_rows, tmp_path):
    # Arrange
    driver_rows[3]["pandemic_phase"] = "Pandemic"
    path = _write(tmp_path / "drivers.csv", driver_rows)

    # Act
    with pytest.raises(ParamError) as exc:
        load_drivers(path)

    # Assert
    assert "row 5" in str(exc.value) and "pandemic_phase" in str(exc.value)


def test_da_syn_drivers_quarter_gap_is_refused(driver_rows, tmp_path):
    # Arrange
    del driver_rows[10]
    path = _write(tmp_path / "drivers.csv", driver_rows)

    # Act / Assert
    with pytest.raises(ParamError, match="missing quarter"):
        load_drivers(path)


def test_da_syn_drivers_bad_quarter_label_is_refused(driver_rows, tmp_path):
    # Arrange
    driver_rows[0]["year_quarter"] = "2018-Q1"
    path = _write(tmp_path / "drivers.csv", driver_rows)

    # Act / Assert
    with pytest.raises(ParamError, match="year_quarter"):
        load_drivers(path)


def test_da_syn_drivers_without_2019_cannot_be_indexed(driver_rows, tmp_path):
    # Arrange
    rows = [r for r in driver_rows if r["year_quarter"].startswith("202")]
    path = _write(tmp_path / "drivers.csv", rows)

    # Act / Assert
    with pytest.raises(ParamError, match="2019"):
        load_drivers(path)


def test_da_syn_drivers_missing_column_gives_clear_error(driver_rows, tmp_path):
    # Arrange
    fields = [f for f in driver_rows[0] if f != "theatre"]
    path = _write(tmp_path / "drivers.csv", driver_rows, fields)

    # Act / Assert
    with pytest.raises(ParamError, match="theatre"):
        load_drivers(path)


def test_da_syn_load_params_reads_both_files_from_a_folder(tmp_path, item_rows, driver_rows):
    # Arrange: the analyst's files dropped into a folder, same names and columns
    _write(tmp_path / "item_parameters.csv", item_rows[:5])
    _write(tmp_path / "region_drivers.csv", driver_rows)

    # Act
    params = load_params(tmp_path)

    # Assert
    assert len(params.items) == 5
    assert params.drivers.last_quarter == (2024, 4)


def test_da_syn_load_params_missing_file_gives_clear_error(tmp_path):
    # Act / Assert
    with pytest.raises(ParamError, match="item_parameters.csv"):
        load_params(tmp_path)


def test_be_seed_02_quarters_after_the_driver_file_carry_its_last_quarter_forward():
    # Arrange: the official data (and so the drivers file) ends in 2024 Q4; the demo
    # ledger runs up to yesterday
    drivers = load_drivers(PARAMS_DIR / "region_drivers.csv")
    last = date(2024, 12, 31)

    # Act / Assert
    for later in (date(2025, 1, 1), date(2026, 11, 30)):
        assert drivers.phase(later) == drivers.phase(last) == "Post-Pandemic"
        assert all(drivers.index(g, later) == drivers.index(g, last) for g in DRIVER_GROUPS)


def test_be_seed_02_days_before_the_driver_file_are_still_refused():
    # Arrange
    drivers = load_drivers(PARAMS_DIR / "region_drivers.csv")

    # Act / Assert
    with pytest.raises(ParamError, match="2017 Q4"):
        drivers.phase(date(2017, 12, 31))
