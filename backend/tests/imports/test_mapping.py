"""BE-IMP-02: column mapping, fixed values, suggestions, IMPORT_MAPPING_INVALID."""
import pytest

from app.core.errors import AppError
from app.services.imports.mapping import ColumnMapping, suggest_mapping, validate_mapping
from tests.support.import_helpers import HEADER, MAPPING


def _problems(mapping: dict, columns=HEADER) -> list[dict]:
    with pytest.raises(AppError) as exc:
        validate_mapping(ColumnMapping.model_validate(mapping), columns)
    assert exc.value.code == "IMPORT_MAPPING_INVALID"
    assert exc.value.status == 422
    return exc.value.details["problems"]


def test_be_imp_02_full_mapping_is_valid():
    # Arrange / Act
    resolved = validate_mapping(ColumnMapping.model_validate(MAPPING), HEADER)

    # Assert
    assert resolved.columns["item_name"] == "Item"


def test_be_imp_02_required_fields_must_be_mapped():
    # Arrange
    mapping = {"columns": {"item_name": "Item"}}

    # Act
    problems = _problems(mapping)

    # Assert
    assert {p["target"] for p in problems} == {"quantity", "occurred_at", "event_type"}


def test_be_imp_02_event_type_can_be_a_fixed_value():
    # Arrange
    mapping = {"columns": {"item_name": "Item", "quantity": "Qty", "occurred_at": "Date"},
               "fixed": {"event_type": "Issued", "department_name": "Pharmacy"}}

    # Act
    resolved = validate_mapping(ColumnMapping.model_validate(mapping), HEADER)

    # Assert
    assert resolved.fixed["event_type"] == "USAGE"  # synonyms resolved up front


@pytest.mark.parametrize("mapping, target, fragment", [
    ({"columns": {**MAPPING["columns"], "quantity": "Amount"}}, "quantity", "not in the file"),
    ({"columns": {**MAPPING["columns"], "colour": "Item"}}, "colour", "unknown field"),
    ({"columns": {**MAPPING["columns"]}, "fixed": {"category": "consumable"}}, "category",
     "both"),
    ({"columns": {k: v for k, v in MAPPING["columns"].items() if k != "event_type"},
      "fixed": {"event_type": "Borrowed"}}, "event_type", "unknown event type"),
    ({"columns": {k: v for k, v in MAPPING["columns"].items() if k != "event_type"},
      "fixed": {"event_type": "Reversal"}}, "event_type", "can't be imported"),
    ({"columns": {**MAPPING["columns"]}, "fixed": {"quantity": "5"}}, "quantity",
     "cannot be a fixed value"),
    ({"columns": {k: v for k, v in MAPPING["columns"].items() if k != "category"},
      "fixed": {"category": "snacks"}}, "category", "unknown category"),
])
def test_be_imp_02_each_problem_is_reported(mapping, target, fragment):
    # Arrange / Act
    problems = _problems(mapping)

    # Assert
    assert any(p["target"] == target and fragment in p["message"] for p in problems), problems


def test_be_imp_02_suggests_targets_from_common_header_names():
    # Arrange
    columns = ["Txn Date", "Drug Name", "Movement", "Qty", "Lot No", "Exp Date",
               "Unit Price (₦)", "Ward", "Issued To", "Vendor", "Reason", "UoM", "Notes"]

    # Act
    suggestion = suggest_mapping(columns)

    # Assert
    assert suggestion == {
        "occurred_at": "Txn Date", "item_name": "Drug Name", "event_type": "Movement",
        "quantity": "Qty", "batch_number": "Lot No", "expiry_date": "Exp Date",
        "unit_cost": "Unit Price (₦)", "department_name": "Ward",
        "to_department_name": "Issued To", "supplier_name": "Vendor", "waste_reason": "Reason",
        "base_unit": "UoM"}


def test_be_imp_02_suggestion_uses_each_column_once():
    # Arrange
    columns = ["Date", "Date"]

    # Act
    suggestion = suggest_mapping(columns)

    # Assert
    assert suggestion == {"occurred_at": "Date"}


def test_regression_suggestion_matches_partial_header_names():
    # Gap found importing mock_hospital_stock_export.csv: only exact header names were
    # recognised, so 4 of its 12 columns had to be mapped by hand.
    # Arrange
    columns = ["Txn Date", "Txn Type", "Drug/Item Description", "Item Class", "UoM", "Qty",
               "Batch No", "Expiry", "Unit Price (NGN)", "Ward/Unit", "Supplier",
               "Write-off Reason"]

    # Act
    suggestion = suggest_mapping(columns)

    # Assert
    assert suggestion == {
        "occurred_at": "Txn Date", "event_type": "Txn Type",
        "item_name": "Drug/Item Description", "category": "Item Class", "base_unit": "UoM",
        "quantity": "Qty", "batch_number": "Batch No", "expiry_date": "Expiry",
        "unit_cost": "Unit Price (NGN)", "department_name": "Ward/Unit",
        "supplier_name": "Supplier", "waste_reason": "Write-off Reason"}


def test_regression_partial_matching_does_not_steal_specific_columns():
    # Arrange: "Expiry Date" contains "date" and "Unit Price" contains "unit"
    columns = ["Expiry Date", "Unit Price", "Movement Date", "Product", "Unit of Measure"]

    # Act
    suggestion = suggest_mapping(columns)

    # Assert
    assert suggestion["expiry_date"] == "Expiry Date"
    assert suggestion["unit_cost"] == "Unit Price"
    assert suggestion["occurred_at"] == "Movement Date"
    assert suggestion["item_name"] == "Product"
    assert suggestion["base_unit"] == "Unit of Measure"
