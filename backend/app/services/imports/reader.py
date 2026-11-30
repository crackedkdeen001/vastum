"""BE-IMP-01: read an uploaded CSV or spreadsheet into a header and numbered rows."""
import csv
import io
from dataclasses import dataclass, field
from typing import Any

from python_calamine import CalamineError, CalamineWorkbook

from app.core.errors import AppError

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10_000
HEADER_SCAN_ROWS = 10
SPREADSHEET_TYPES = ("xlsx", "xls", "xlsb", "ods")

_ZIP = b"PK\x03\x04"                      # xlsx, xlsb, ods
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # legacy .xls


@dataclass
class FileRow:
    row: int                 # 1-based row number as shown in the spreadsheet
    values: list[Any]


@dataclass
class ParsedFile:
    file_type: str
    columns: list[str]
    header_row: int
    rows: list[FileRow] = field(default_factory=list)
    sheet_name: str | None = None


def file_error(message: str, status: int = 422) -> AppError:
    return AppError("VALIDATION_ERROR", message, status=status, details={"field": "file"})


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _file_type(name: str, data: bytes) -> str:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext in SPREADSHEET_TYPES:
        if not data.startswith(_OLE if ext == "xls" else _ZIP):
            raise file_error(f"This file is not a valid .{ext} spreadsheet")
        return ext
    if ext in ("csv", "txt", ""):
        return "csv"
    raise file_error("Upload a CSV file or a spreadsheet (.xlsx, .xls, .xlsb, .ods)")


def _decode_csv(data: bytes) -> list[list[str]]:
    if b"\x00" in data[:8192] or data.startswith(b"%PDF"):
        raise file_error("This file doesn't look like a CSV")
    for encoding in ("utf-8-sig", "latin-1"):  # latin-1 always decodes: the fallback
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:16_384]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return list(csv.reader(io.StringIO(text), dialect))


def _read_spreadsheet(data: bytes) -> tuple[str, list[list[Any]]]:
    try:
        book = CalamineWorkbook.from_object(io.BytesIO(data))
        for name in book.sheet_names:
            rows = book.get_sheet_by_name(name).to_python()
            if any(not _blank(v) for r in rows for v in r):
                return name, rows
    except (CalamineError, ValueError, OSError) as exc:
        raise file_error("This spreadsheet could not be read") from exc
    raise file_error("The spreadsheet has no data")


def _find_header(rows: list[list[Any]]) -> int:
    """Index of the header: the first of the top rows whose filled cells are all text and
    which is at least half as wide as the widest of those rows (skips title rows)."""
    top = rows[:HEADER_SCAN_ROWS]
    widest = max((sum(not _blank(v) for v in r) for r in top), default=0)
    for i, r in enumerate(top):
        filled = [v for v in r if not _blank(v)]
        if (len(filled) >= 2 and len(filled) * 2 >= widest
                and all(isinstance(v, str) for v in filled)
                and not all(_looks_numeric(v) for v in filled)):
            return i
    raise file_error("Couldn't find a header row with column names in the first 10 rows")


def _looks_numeric(value: str) -> bool:
    try:
        float(value.replace(",", ""))
        return True
    except ValueError:
        return False


def _column_names(header: list[Any]) -> list[str]:
    names, seen = [], {}
    for i, raw in enumerate(header, start=1):
        name = str(raw).strip() if not _blank(raw) else f"Column {i}"
        count = seen.get(name.lower(), 0) + 1
        seen[name.lower()] = count
        names.append(name if count == 1 else f"{name} ({count})")
    return names


def read_file(name: str, data: bytes) -> ParsedFile:
    if not data:
        raise file_error("The file is empty")
    if len(data) > MAX_BYTES:
        raise file_error("Files can be at most 5 MB", status=413)
    file_type = _file_type(name, data)
    sheet_name = None
    if file_type == "csv":
        rows: list[list[Any]] = _decode_csv(data)
    else:
        sheet_name, rows = _read_spreadsheet(data)

    header_index = _find_header(rows)
    header = list(rows[header_index])
    while header and _blank(header[-1]):  # trailing empty columns
        header.pop()
    columns = _column_names(header)
    width = len(columns)

    parsed = ParsedFile(file_type=file_type, columns=columns, header_row=header_index + 1,
                        sheet_name=sheet_name)
    for i, values in enumerate(rows[header_index + 1:], start=header_index + 2):
        if all(_blank(v) for v in values):
            continue
        cells = [("" if v is None else v) for v in list(values)[:width]]
        cells += [""] * (width - len(cells))
        parsed.rows.append(FileRow(row=i, values=cells))
        if len(parsed.rows) > MAX_ROWS:
            raise file_error(f"Files can have at most {MAX_ROWS:,} rows of data; "
                             "split the file and import each part")
    return parsed
