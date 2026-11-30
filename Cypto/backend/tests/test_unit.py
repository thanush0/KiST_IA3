from datetime import date

import pytest

from app import security
from app.encoding import (
    MAX_VALUE,
    EncodingError,
    describe_predicate,
    encode_attributes,
    encode_value,
    resolve_bounds,
    schema_hash,
    validate_fields,
    validate_predicates,
)
from app.ratelimit import RateLimiter

FIELDS = [
    {"name": "date_of_birth", "label": "Date of birth", "type": "date"},
    {"name": "country", "label": "Country", "type": "string"},
    {"name": "tier", "label": "Tier", "type": "number"},
    {"name": "verified", "label": "Verified", "type": "boolean"},
]


def test_password_hash_roundtrip():
    stored = security.hash_password("correct horse battery")
    assert stored.startswith("scrypt$")
    assert "correct horse" not in stored
    assert security.verify_password("correct horse battery", stored)
    assert not security.verify_password("wrong", stored)
    assert not security.verify_password("anything", None)
    assert not security.verify_password("anything", "garbage")
    assert security.hash_password("correct horse battery") != stored  # salted


def test_secret_encryption_is_bound_to_context():
    sealed = security.encrypt_secret("ab" * 32, "issuer-1")
    assert "abab" not in sealed
    assert security.decrypt_secret(sealed, "issuer-1") == "ab" * 32
    with pytest.raises(RuntimeError):
        security.decrypt_secret(sealed, "issuer-2")


def test_random_values():
    assert int(security.random_field_element()) < security.FIELD_SIZE
    assert security.new_token() != security.new_token()
    assert len(security.token_hash("x")) == 64
    assert security.new_receipt_code().startswith("PP-")


def test_encode_values():
    assert encode_value("date", "1990-05-17", "d") == 19900517
    assert encode_value("number", 42, "n") == 42
    assert encode_value("boolean", True, "b") == 1
    a = encode_value("string", " IN ", "s")
    assert a == encode_value("string", "IN", "s") and 0 < a < 2**63
    assert a != encode_value("string", "US", "s")
    for ftype, bad in [
        ("date", "17/05/1990"),
        ("date", 5),
        ("number", -1),
        ("number", 1.5),
        ("number", True),
        ("number", 2**60),
        ("boolean", 1),
        ("string", ""),
        ("string", "x" * 201),
    ]:
        with pytest.raises(EncodingError):
            encode_value(ftype, bad, "f")


def test_validate_fields():
    assert validate_fields([{"name": "tier", "type": "number"}])[0]["label"] == "Tier"
    for bad in (
        [],
        [{"name": "Bad Name", "type": "number"}],
        [{"name": "a", "type": "float"}],
        [{"name": "a", "type": "number"}, {"name": "a", "type": "date"}],
        [{"name": f"f{i}", "type": "number"} for i in range(5)],
    ):
        with pytest.raises(EncodingError):
            validate_fields(bad)


def test_schema_hash_is_stable_and_distinct():
    h = schema_hash("issuer", "Identity", FIELDS)
    assert h == schema_hash("issuer", "Identity", FIELDS)
    assert h != schema_hash("other", "Identity", FIELDS)
    assert h != schema_hash("issuer", "Identity", FIELDS[:3])
    assert int(h) < security.FIELD_SIZE


def test_encode_attributes():
    attrs = {"date_of_birth": "1990-05-17", "country": "IN", "tier": 3, "verified": False}
    normalized, values = encode_attributes(FIELDS, attrs)
    assert normalized == attrs
    assert values[0] == "19900517" and values[2] == "3" and values[3] == "0"
    with pytest.raises(EncodingError, match="missing"):
        encode_attributes(FIELDS, {"country": "IN"})
    with pytest.raises(EncodingError, match="unknown"):
        encode_attributes(FIELDS, {**attrs, "extra": 1})
    # unused slots are zero
    assert encode_attributes(FIELDS[2:3], {"tier": 9})[1] == ["9", "0", "0", "0"]


def test_bounds():
    today = date(2026, 11, 13)
    preds = validate_predicates(
        FIELDS,
        [
            {"field": "date_of_birth", "op": "age_gte", "value": 18},
            {"field": "tier", "op": "between", "value": 2, "value2": 5},
            {"field": "verified", "op": "eq", "value": True},
        ],
    )
    lower, upper = resolve_bounds(FIELDS, preds, today)
    assert (lower[0], upper[0]) == ("0", "20081113")
    assert (lower[1], upper[1]) == ("0", str(MAX_VALUE))
    assert (lower[2], upper[2]) == ("2", "5")
    assert (lower[3], upper[3]) == ("1", "1")
    # leap day birthdays
    _, upper = resolve_bounds(
        FIELDS, [{"field": "date_of_birth", "op": "age_gte", "value": 18}], date(2028, 2, 29)
    )
    assert upper[0] == "20100228"


def test_invalid_predicates():
    for bad in (
        [{"field": "nope", "op": "eq", "value": 1}],
        [{"field": "country", "op": "gte", "value": "IN"}],
        [{"field": "tier", "op": "between", "value": 5, "value2": 2}],
        [{"field": "tier", "op": "eq", "value": 1}, {"field": "tier", "op": "gte", "value": 1}],
        [{"field": "date_of_birth", "op": "age_gte", "value": 0}],
        [{"field": "tier", "op": "eq", "value": "three"}],
    ):
        with pytest.raises(EncodingError):
            validate_predicates(FIELDS, bad)


def test_describe():
    assert (
        describe_predicate(FIELDS, {"field": "date_of_birth", "op": "age_gte", "value": 18})
        == "Age (from Date of birth) is at least 18"
    )
    assert describe_predicate(FIELDS, {"field": "tier", "op": "gte", "value": 2}) == (
        "Tier is at least 2"
    )


def test_rate_limiter():
    rl = RateLimiter()
    results = [rl.check("1.1.1.1", "POST", "/api/auth/login") for _ in range(12)]
    assert results[:10] == [None] * 10
    assert results[10] is not None and results[11] is not None
    assert rl.check("2.2.2.2", "POST", "/api/auth/login") is None  # per IP
    assert rl.check("1.1.1.1", "GET", "/api/auth/me") is None  # per bucket
    assert rl.check("1.1.1.1", "GET", "/index.html") is None
    rl.enabled = False
    assert rl.check("1.1.1.1", "POST", "/api/auth/login") is None


def test_proof_shape_rejects_out_of_field_values():
    from app.presentations import ProofIn, ProofRejected, check_shape

    from app.security import BASE_FIELD_SIZE, FIELD_SIZE

    payload = {
        "challenge": "1",
        "proof": {
            "pi_a": ["0", "0", "1"],
            "pi_b": [["0", "0"], ["0", "0"], ["1", "0"]],
            "pi_c": ["0", "0", "1"],
            "protocol": "groth16",
            "curve": "bn128",
        },
        "public_signals": ["0"] * 17,
    }
    check_shape(ProofIn.model_validate(payload))

    invalid_signal = {**payload, "public_signals": [str(FIELD_SIZE), *(["0"] * 16)]}
    with pytest.raises(ProofRejected, match="Malformed proof"):
        check_shape(ProofIn.model_validate(invalid_signal))

    invalid_challenge = {**payload, "challenge": str(FIELD_SIZE)}
    with pytest.raises(ProofRejected, match="Malformed proof"):
        check_shape(ProofIn.model_validate(invalid_challenge))

    # A proof coordinate may be valid in Fq even when it is above the scalar
    # modulus Fr; do not reject it using the public-signal limit.
    valid_base_coordinate = {
        **payload,
        "proof": {**payload["proof"], "pi_a": [str(FIELD_SIZE), "0", "1"]},
    }
    check_shape(ProofIn.model_validate(valid_base_coordinate))

    invalid_base_coordinate = {
        **payload,
        "proof": {**payload["proof"], "pi_a": [str(BASE_FIELD_SIZE), "0", "1"]},
    }
    with pytest.raises(ProofRejected, match="Malformed proof"):
        check_shape(ProofIn.model_validate(invalid_base_coordinate))
