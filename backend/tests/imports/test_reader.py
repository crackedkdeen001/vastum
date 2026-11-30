"""BE-IMP-01: reading CSV and spreadsheets, header detection, limits."""
import datetime as dt

import pytest

from app.core.errors import AppError
from app.services.imports.reader import MAX_ROWS, read_file
from tests.support.import_helpers import HEADER, csv_bytes, row, xlsx_bytes


@pytest.mark.parametrize("delimiter", [",", ";", "\t"])
def test_be_imp_01_csv_delimiter_is_detected(delimiter):
    # Arrange
    data = csv_bytes([row(), row(item="Syringe")], delimiter=delimiter)

    # Act
    parsed = read_file("stock.csv", data)

    # Assert
    assert parsed.file_type == "csv"
    assert parsed.columns == HEADER
    assert [r.values[1] for r in parsed.rows] == ["Gloves", "Syringe"]


def test_be_imp_01_utf8_bom_is_stripped_from_the_first_header():
    # Arrange
    data = csv_bytes([row()], encoding="utf-8-sig")

    # Act
    parsed = read_file("stock.csv", data)

    # Assert
    assert parsed.columns[0] == "Date"


def test_be_imp_01_latin1_csv_is_decoded():
    # Arrange
    data = csv_bytes([row(item="Pâte dentifrice")], encoding="latin-1")

    # Act
    parsed = read_file("stock.csv", data)

    # Assert
    assert parsed.rows[0].values[1] == "Pâte dentifrice"


@pytest.mark.parametrize("build, name", [(csv_bytes, "stock.csv"), (xlsx_bytes, "stock.xlsx")])
def test_be_imp_01_header_is_found_below_title_rows(build, name):
    # Arrange
    data = build([row()], title_rows=[["Monthly stock export"], ["Generated 2024-03-31"], []])

    # Act
    parsed = read_file(name, data)

    # Assert
    assert parsed.columns == HEADER
    assert parsed.header_row == 4
    assert parsed.rows[0].row == 5  # spreadsheet row number, as the admin sees it


def test_be_imp_01_blank_rows_are_skipped_and_row_numbers_kept():
    # Arrange
    data = csv_bytes([row(), [""] * len(HEADER), row(item="Syringe")])

    # Act
    parsed = read_file("stock.csv", data)

    # Assert
    assert [(r.row, r.values[1]) for r in parsed.rows] == [(2, "Gloves"), (4, "Syringe")]


def test_be_imp_01_empty_and_duplicate_headers_get_names():
    # Arrange
    data = csv_bytes([["1", "2", "3", "4"]], header=["Qty", "", "Qty", "Item"])

    # Act
    parsed = read_file("stock.csv", data)

    # Assert
    assert parsed.columns == ["Qty", "Column 2", "Qty (2)", "Item"]


def test_be_imp_01_xlsx_keeps_cell_types():
    # Arrange
    data = xlsx_bytes([[dt.date(2024, 3, 5), "Gloves", "Received", 12, 123, None, 2500.5,
                        "Pharmacy", None, None, None, None, None]])

    # Act
    parsed = read_file("stock.xlsx", data)

    # Assert
    values = parsed.rows[0].values
    assert parsed.file_type == "xlsx"
    assert parsed.sheet_name == "Sheet"
    assert values[0] == dt.date(2024, 3, 5)
    assert (values[3], values[4], values[6]) == (12.0, 123.0, 2500.5)


@pytest.mark.parametrize("name, data", [
    ("report.pdf", b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj"),
    ("stock.csv", b"\x00\x01\x02binary\x00junk"),
    ("stock.csv", b""),
    ("stock.xlsx", b"PK\x03\x04 not really a workbook"),
])
def test_be_imp_01_unreadable_files_are_rejected(name, data):
    # Arrange / Act
    with pytest.raises(AppError) as exc:
        read_file(name, data)

    # Assert
    assert exc.value.status == 422
    assert exc.value.details == {"field": "file"}


def test_be_imp_01_file_without_a_header_row_is_rejected():
    # Arrange
    data = csv_bytes([["1", "2"], ["3", "4"]], header=None)

    # Act / Assert
    with pytest.raises(AppError, match="header"):
        read_file("stock.csv", data)


def test_be_imp_01_more_than_10000_rows_is_rejected():
    # Arrange
    data = csv_bytes([row() for _ in range(MAX_ROWS + 1)])

    # Act / Assert
    with pytest.raises(AppError, match="10,000"):
        read_file("stock.csv", data)


def test_be_imp_01_exactly_10000_rows_is_fine():
    # Arrange
    data = csv_bytes([row() for _ in range(MAX_ROWS)])

    # Act
    parsed = read_file("stock.csv", data)

    # Assert
    assert len(parsed.rows) == MAX_ROWS
