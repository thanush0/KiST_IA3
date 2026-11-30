"""Safe parsing of the bulk-issuance CSV.

File-level problems (not UTF-8, wrong header, too large) raise CsvError and nothing
is issued. Row-level problems are reported per row so valid rows still go through.
"""

import csv
import io
import re
from dataclasses import dataclass
from typing import Any

from .security import clean_email


class CsvError(ValueError):
    pass


@dataclass
class ParsedRow:
    line: int
    email: str | None = None
    name: str = ""
    attributes: dict[str, Any] | None = None
    error: str | None = None


_WHOLE = re.compile(r"\d{1,16}")
_TRUE = {"true", "yes", "1"}
_FALSE = {"false", "no", "0"}


def _coerce(ftype: str, raw: str) -> Any:
    """CSV cells are text; hand encode_attributes the types it validates."""
    value = raw.strip()
    if ftype == "number" and _WHOLE.fullmatch(value):
        return int(value)
    if ftype == "boolean":
        if value.lower() in _TRUE:
            return True
        if value.lower() in _FALSE:
            return False
    return value


def parse_csv(raw: bytes, fields: list[dict[str, str]], max_rows: int) -> list[ParsedRow]:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise CsvError("The file must be UTF-8 encoded text") from None
    if "\x00" in text:
        raise CsvError("The file is not a valid CSV (binary content)")

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    names = [f["name"] for f in fields]
    types = {f["name"]: f["type"] for f in fields}
    rows: list[ParsedRow] = []
    header: list[str] | None = None
    try:
        for cells in reader:
            if not any(cell.strip() for cell in cells):
                continue
            if header is None:
                header = [cell.strip().lower() for cell in cells]
                _check_header(header, names)
                continue
            if len(rows) >= max_rows:
                raise CsvError(f"Too many rows: at most {max_rows} per upload")
            rows.append(_parse_row(reader.line_num, cells, header, names, types))
    except csv.Error as exc:
        raise CsvError(f"The file is not a valid CSV ({exc})") from None
    if header is None:
        raise CsvError("The file is empty")
    if not rows:
        raise CsvError("The file has a header but no rows")
    return rows


def _check_header(header: list[str], names: list[str]) -> None:
    if len(set(header)) != len(header):
        raise CsvError("The header has duplicate column names")
    allowed = {"email", "name", *names}
    if "email" not in header:
        raise CsvError("The header must contain an 'email' column")
    unknown = [h for h in header if h not in allowed]
    if unknown:
        raise CsvError(f"Unknown column(s): {', '.join(sorted(set(unknown))[:5])}")
    missing = [n for n in names if n not in header]
    if missing:
        raise CsvError(f"Missing column(s) for this credential type: {', '.join(missing)}")


def _parse_row(
    line: int, cells: list[str], header: list[str], names: list[str], types: dict[str, str]
) -> ParsedRow:
    row = ParsedRow(line=line)
    if len(cells) != len(header):
        row.error = f"Expected {len(header)} columns but found {len(cells)}"
        return row
    values = dict(zip(header, cells, strict=True))
    try:
        row.email = clean_email(values["email"])
    except ValueError:
        row.error = "Invalid email address"
        return row
    row.name = " ".join(values.get("name", "").split())[:200] or row.email
    row.attributes = {n: _coerce(types[n], values[n]) for n in names}
    return row
