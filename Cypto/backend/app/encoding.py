"""Maps human credential attributes and verifier predicates onto circuit values.

The circuit knows only four 64-bit unsigned attribute slots and proves, for
each slot, lower <= value <= upper. Everything here reduces to that.
"""

import hashlib
import json
import re
from datetime import date
from typing import Any

N_ATTRS = 4
MAX_VALUE = 2**64 - 1
MAX_NUMBER = 2**53 - 1  # stays exact in JavaScript
NEVER_EXPIRES = 253402300799  # 9999-12-31T23:59:59Z

FIELD_TYPES = ("number", "date", "boolean", "string")
OPS_BY_TYPE: dict[str, tuple[str, ...]] = {
    "number": ("eq", "gte", "lte", "between"),
    "date": ("gte", "lte", "between", "age_gte"),
    "boolean": ("eq",),
    "string": ("eq",),
}

_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


class EncodingError(ValueError):
    pass


def validate_fields(fields: list[dict[str, Any]]) -> list[dict[str, str]]:
    if not 1 <= len(fields) <= N_ATTRS:
        raise EncodingError(f"a schema needs between 1 and {N_ATTRS} fields")
    cleaned: list[dict[str, str]] = []
    seen: set[str] = set()
    for field in fields:
        name = str(field.get("name", "")).strip()
        label = str(field.get("label", "")).strip() or name.replace("_", " ").capitalize()
        ftype = field.get("type")
        if not _NAME_RE.match(name):
            raise EncodingError(
                f"invalid field name '{name}': use lowercase letters, digits and underscores"
            )
        if name in seen:
            raise EncodingError(f"duplicate field name '{name}'")
        if ftype not in FIELD_TYPES:
            raise EncodingError(f"field '{name}' has unknown type '{ftype}'")
        if len(label) > 60:
            raise EncodingError(f"label for '{name}' is too long")
        seen.add(name)
        cleaned.append({"name": name, "label": label, "type": ftype})
    return cleaned


def schema_hash(issuer_id: str, name: str, fields: list[dict[str, str]]) -> str:
    canonical = json.dumps(
        {
            "issuer": issuer_id,
            "name": name,
            "fields": [[f["name"], f["type"]] for f in fields],
        },
        separators=(",", ":"),
        sort_keys=True,
    )
    digest = hashlib.sha256(canonical.encode()).digest()
    return str(int.from_bytes(digest[:31], "big"))  # 248 bits < field size


def _parse_date(value: Any, name: str) -> date:
    if not isinstance(value, str):
        raise EncodingError(f"'{name}' must be a date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise EncodingError(f"'{name}' must be a date (YYYY-MM-DD)") from exc


def _date_to_int(d: date) -> int:
    return d.year * 10000 + d.month * 100 + d.day


def encode_value(ftype: str, value: Any, name: str) -> int:
    if ftype == "number":
        if isinstance(value, bool) or not isinstance(value, int):
            raise EncodingError(f"'{name}' must be a whole number")
        if not 0 <= value <= MAX_NUMBER:
            raise EncodingError(f"'{name}' must be between 0 and {MAX_NUMBER}")
        return value
    if ftype == "date":
        return _date_to_int(_parse_date(value, name))
    if ftype == "boolean":
        if not isinstance(value, bool):
            raise EncodingError(f"'{name}' must be true or false")
        return int(value)
    if ftype == "string":
        if not isinstance(value, str) or not value.strip():
            raise EncodingError(f"'{name}' must be non-empty text")
        if len(value) > 200:
            raise EncodingError(f"'{name}' is too long")
        digest = hashlib.sha256(value.strip().encode()).digest()
        return int.from_bytes(digest[:8], "big") >> 1  # 63 bits, equality only
    raise EncodingError(f"unknown field type '{ftype}'")


def normalize_value(ftype: str, value: Any) -> Any:
    return value.strip() if ftype == "string" and isinstance(value, str) else value


def encode_attributes(
    fields: list[dict[str, str]], attributes: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """Returns (normalized attributes, the 4 circuit values as decimal strings)."""
    unknown = set(attributes) - {f["name"] for f in fields}
    if unknown:
        raise EncodingError(f"unknown attribute(s): {', '.join(sorted(unknown))}")
    normalized: dict[str, Any] = {}
    values = [0] * N_ATTRS
    for index, field in enumerate(fields):
        name = field["name"]
        if name not in attributes or attributes[name] is None or attributes[name] == "":
            raise EncodingError(f"missing value for '{field['label']}'")
        values[index] = encode_value(field["type"], attributes[name], name)
        normalized[name] = normalize_value(field["type"], attributes[name])
    return normalized, [str(v) for v in values]


def validate_predicates(
    fields: list[dict[str, str]], predicates: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    by_name = {f["name"]: f for f in fields}
    cleaned: list[dict[str, Any]] = []
    seen: set[str] = set()
    for predicate in predicates:
        name = predicate.get("field")
        op = predicate.get("op")
        if name not in by_name:
            raise EncodingError(f"unknown field '{name}'")
        if name in seen:
            raise EncodingError(f"only one condition per field is allowed ('{name}')")
        seen.add(name)
        ftype = by_name[name]["type"]
        if op not in OPS_BY_TYPE[ftype]:
            raise EncodingError(f"condition '{op}' is not available for {ftype} fields")
        item: dict[str, Any] = {"field": name, "op": op}
        if op == "age_gte":
            years = predicate.get("value")
            if isinstance(years, bool) or not isinstance(years, int) or not 0 < years <= 150:
                raise EncodingError("minimum age must be a whole number between 1 and 150")
            item["value"] = years
        else:
            low = encode_value(ftype, predicate.get("value"), name)
            item["value"] = normalize_value(ftype, predicate.get("value"))
            if op == "between":
                high = encode_value(ftype, predicate.get("value2"), name)
                if low > high:
                    raise EncodingError(f"range for '{name}' is empty")
                item["value2"] = predicate.get("value2")
        cleaned.append(item)
    return cleaned


def _years_before(today: date, years: int) -> date:
    try:
        return today.replace(year=today.year - years)
    except ValueError:  # 29 February
        return today.replace(year=today.year - years, day=28)


def resolve_bounds(
    fields: list[dict[str, str]], predicates: list[dict[str, Any]], today: date
) -> tuple[list[str], list[str]]:
    """Turns predicates into the per-slot [lower, upper] ranges the circuit checks."""
    lower = [0] * N_ATTRS
    upper = [MAX_VALUE] * N_ATTRS
    index_of = {f["name"]: i for i, f in enumerate(fields)}
    type_of = {f["name"]: f["type"] for f in fields}
    for predicate in predicates:
        name, op = predicate["field"], predicate["op"]
        slot, ftype = index_of[name], type_of[name]
        if op == "age_gte":
            # born on or before (today - N years)
            upper[slot] = _date_to_int(_years_before(today, predicate["value"]))
            continue
        value = encode_value(ftype, predicate["value"], name)
        if op == "eq":
            lower[slot] = upper[slot] = value
        elif op == "gte":
            lower[slot] = value
        elif op == "lte":
            upper[slot] = value
        elif op == "between":
            lower[slot] = value
            upper[slot] = encode_value(ftype, predicate["value2"], name)
    return [str(v) for v in lower], [str(v) for v in upper]


def describe_predicate(fields: list[dict[str, str]], predicate: dict[str, Any]) -> str:
    field = next(f for f in fields if f["name"] == predicate["field"])
    label, ftype, op, value = field["label"], field["type"], predicate["op"], predicate["value"]
    if op == "age_gte":
        return f"Age (from {label}) is at least {value}"
    if ftype == "boolean":
        return f"{label} is {'true' if value else 'false'}"
    if ftype == "string":
        return f'{label} is "{value}"'
    if ftype == "date":
        if op == "gte":
            return f"{label} is on or after {value}"
        if op == "lte":
            return f"{label} is on or before {value}"
        return f"{label} is between {value} and {predicate['value2']}"
    if op == "eq":
        return f"{label} equals {value}"
    if op == "gte":
        return f"{label} is at least {value}"
    if op == "lte":
        return f"{label} is at most {value}"
    return f"{label} is between {value} and {predicate['value2']}"
