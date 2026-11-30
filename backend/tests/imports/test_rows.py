"""BE-IMP-04: turning one file row into a stock event."""
import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from app.services.imports.mapping import ColumnMapping, validate_mapping
from app.services.imports.reader import FileRow
from app.services.imports.rows import RowError, prepare_row, sort_key
from tests.support.import_helpers import HEADER, MAPPING, row

LAGOS = ZoneInfo("Africa/Lagos")
RESOLVED = validate_mapping(ColumnMapping.model_validate(MAPPING), HEADER)


def _prep(values, file_type="csv", mapping=RESOLVED):
    return prepare_row(FileRow(row=7, values=values), HEADER, mapping, file_type)


def _error(values, file_type="csv") -> RowError:
    result = _prep(values, file_type)
    assert isinstance(result, RowError), result
    return result


# ---- quantity --------------------------------------------------------------

@pytest.mark.parametrize("raw, expected", [("12", 12), (12.0, 12), ("1,000", 1000), (" 7 ", 7)])
def test_be_imp_04_quantity_whole_numbers(raw, expected):
    # Arrange / Act
    prepared = _prep(row(qty=raw))

    # Assert
    assert prepared.quantity == expected


@pytest.mark.parametrize("raw", ["12.5", 12.5, "abc", ""])
def test_be_imp_04_quantity_must_be_a_whole_number(raw):
    # Arrange / Act
    error = _error(row(qty=raw))

    # Assert
    assert (error.row, error.code) == (7, "VALIDATION_ERROR")
    assert "quantity" in error.message


# ---- dates -----------------------------------------------------------------

@pytest.mark.parametrize("raw, expected", [
    ("2024-03-05", dt.datetime(2024, 3, 5, tzinfo=LAGOS)),
    ("05/03/2024", dt.datetime(2024, 3, 5, tzinfo=LAGOS)),       # day first: 5 March
    ("03/04/2024", dt.datetime(2024, 4, 3, tzinfo=LAGOS)),       # 3 April, not 4 March
    ("2024-03-05 14:30", dt.datetime(2024, 3, 5, 14, 30, tzinfo=LAGOS)),
    ("05/03/2024 14:30", dt.datetime(2024, 3, 5, 14, 30, tzinfo=LAGOS)),
    ("2024-03-05T14:30:00+00:00", dt.datetime(2024, 3, 5, 14, 30, tzinfo=dt.UTC)),
    (dt.date(2024, 3, 5), dt.datetime(2024, 3, 5, tzinfo=LAGOS)),
    (dt.datetime(2024, 3, 5, 14, 30), dt.datetime(2024, 3, 5, 14, 30, tzinfo=LAGOS)),
])
def test_be_imp_04_dates(raw, expected):
    # Arrange / Act
    prepared = _prep(row(date=raw))

    # Assert
    assert prepared.occurred_at == expected


@pytest.mark.parametrize("raw", ["13/13/2024", "March 5th", "", "2024-02-30"])
def test_be_imp_04_bad_dates_are_rejected(raw):
    # Arrange / Act
    error = _error(row(date=raw))

    # Assert
    assert "date" in error.message


def test_be_imp_04_expiry_date_formats():
    # Arrange / Act
    prepared = _prep(row(expiry="31/12/2026"))

    # Assert
    assert prepared.expiry_date == dt.date(2026, 12, 31)


# ---- money -----------------------------------------------------------------

@pytest.mark.parametrize("raw, kobo", [("₦2,500.50", 250_050), (2500.5, 250_050),
                                       ("NGN 100", 10_000), ("0.005", 1), ("1,200", 120_000)])
def test_be_imp_04_naira_is_converted_to_kobo(raw, kobo):
    # Arrange / Act
    prepared = _prep(row(price=raw))

    # Assert
    assert prepared.unit_cost_kobo == kobo


def test_be_imp_04_empty_price_is_no_price():
    # Arrange / Act
    prepared = _prep(row(price="", type_="Issued"))

    # Assert
    assert prepared.unit_cost_kobo is None


@pytest.mark.parametrize("raw", ["-5", "free", "₦"])
def test_be_imp_04_bad_prices_are_rejected(raw):
    # Arrange / Act
    error = _error(row(price=raw))

    # Assert
    assert "unit cost" in error.message


# ---- event types and reasons ------------------------------------------------

@pytest.mark.parametrize("raw, expected", [
    ("Received", "STOCK_IN"), ("purchase", "STOCK_IN"), ("STOCK_IN", "STOCK_IN"),
    ("Issued", "USAGE"), ("dispensed", "USAGE"), ("Out", "USAGE"),
    ("Wasted", "WASTE"), ("Count", "COUNT_ADJUST"), ("Stock count", "COUNT_ADJUST"),
    ("Transferred", "TRANSFER"),
])
def test_be_imp_02_event_type_synonyms(raw, expected):
    # Arrange
    extra = {"to": "Emergency"} if expected == "TRANSFER" else {}
    reason = {"reason": "Damaged"} if expected == "WASTE" else {}

    # Act
    prepared = _prep(row(type_=raw, **extra, **reason))

    # Assert
    assert prepared.event_type == expected


def test_be_imp_02_expired_means_waste_with_reason_expired():
    # Arrange / Act
    prepared = _prep(row(type_="Expired"))

    # Assert
    assert (prepared.event_type, prepared.waste_reason) == ("WASTE", "EXPIRED")


@pytest.mark.parametrize("raw, expected", [("damaged", "DAMAGED"), ("Spoilt", "SPOILED"),
                                           ("lost", "LOST"), ("Overstock", "OVERSTOCK_DISPOSAL")])
def test_be_imp_04_waste_reason_synonyms(raw, expected):
    # Arrange / Act
    prepared = _prep(row(type_="Waste", reason=raw))

    # Assert
    assert prepared.waste_reason == expected


@pytest.mark.parametrize("raw, fragment", [("Borrowed", "unknown event type"),
                                           ("Reversal", "can't be imported")])
def test_be_imp_02_unknown_or_reversal_type_is_rejected(raw, fragment):
    # Arrange / Act
    error = _error(row(type_=raw))

    # Assert
    assert fragment in error.message


def test_be_imp_04_transfer_needs_a_destination():
    # Arrange / Act
    missing = _error(row(type_="Transfer", to=""))
    same = _error(row(type_="Transfer", department="Pharmacy", to="pharmacy"))

    # Assert
    assert "destination" in missing.message
    assert "same" in same.message


def test_be_imp_04_transfer_with_destination():
    # Arrange / Act
    prepared = _prep(row(type_="Transfer", to="Emergency"))

    # Assert
    assert (prepared.department_name, prepared.to_department_name) == ("Pharmacy", "Emergency")


# ---- batch numbers ------------------------------------------------------------

def test_be_imp_04_numeric_spreadsheet_batch_is_kept_as_given_with_a_warning():
    # Arrange / Act
    prepared = _prep(row(batch=123.0), file_type="xlsx")

    # Assert
    assert prepared.batch_number == "123.0"
    assert [w["code"] for w in prepared.warnings] == ["BATCH_NUMBER_NUMERIC"]


def test_be_imp_04_csv_batch_is_text_and_not_warned():
    # Arrange / Act
    prepared = _prep(row(batch="00123"))

    # Assert
    assert (prepared.batch_number, prepared.warnings) == ("00123", [])


def test_be_imp_04_stock_in_without_batch_gets_a_generated_one():
    # Arrange / Act
    dated = _prep(row(batch="", expiry="2025-06-30", price="2,500"))
    undated = _prep(row(batch="", expiry="", price=""))

    # Assert
    assert dated.batch_number == "IMPORT-2025-06-30-250000"
    assert undated.batch_number == "IMPORT-NOEXP-NOCOST"


def test_be_imp_04_usage_without_batch_lets_the_ledger_pick():
    # Arrange / Act
    prepared = _prep(row(type_="Issued", batch=""))

    # Assert
    assert prepared.batch_number is None


# ---- names, categories, fixed values --------------------------------------------

def test_be_imp_04_unknown_category_is_rejected():
    # Arrange / Act
    error = _error(row(category="snacks"))

    # Assert
    assert "category" in error.message


def test_be_imp_02_fixed_values_fill_unmapped_fields():
    # Arrange
    mapping = validate_mapping(ColumnMapping.model_validate({
        "columns": {"item_name": "Item", "quantity": "Qty", "occurred_at": "Date"},
        "fixed": {"event_type": "Issued", "department_name": "Theatre"}}), HEADER)

    # Act
    prepared = _prep(row(type_="Received", department="Pharmacy"), mapping=mapping)

    # Assert
    assert (prepared.event_type, prepared.department_name) == ("USAGE", "Theatre")


def test_be_imp_04_original_values_are_kept_for_the_report():
    # Arrange / Act
    error = _error(row(qty="lots"))

    # Assert
    assert error.values["Qty"] == "lots"
    assert error.values["Item"] == "Gloves"


# ---- ordering (decision 6) --------------------------------------------------------

def test_be_imp_05_same_timestamp_orders_deliveries_then_outflows_then_counts():
    # Arrange
    usage = _prep(row(type_="Issued"))
    count = _prep(row(type_="Count"))
    stock = _prep(row(type_="Received"))

    # Act
    ordered = sorted([count, usage, stock], key=sort_key)

    # Assert
    assert [p.event_type for p in ordered] == ["STOCK_IN", "USAGE", "COUNT_ADJUST"]


# ---- regressions (found importing mock_hospital_stock_export.csv) ----------

@pytest.mark.parametrize("qty", ["-4", "0", -4.0])
def test_regression_non_positive_quantity_says_so(qty):
    # Gap: a quantity of -4 got the vague "check the quantity, batch number and unit cost".
    # Arrange / Act
    error = _error(row(type_="Issued", qty=qty))

    # Assert
    assert "quantity must be more than 0" in error.message
    assert str(int(float(qty))) in error.message


def test_regression_count_of_zero_is_allowed_but_negative_is_not():
    # Arrange / Act
    zero = _prep(row(type_="Count", qty="0"))
    negative = _error(row(type_="Count", qty="-1"))

    # Assert
    assert zero.quantity == 0
    assert "counted quantity can't be negative" in negative.message
