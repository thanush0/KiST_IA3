"""Proof checks shared by the reusable verification requests (routers/public.py) and
the per-interaction merchant checks (routers/checks.py).

Nothing here trusts the client: every public signal that the server fixed (issuer key,
credential type, registry root, time, claim bounds, scope and nonce) is compared with the
server's own value, then the Groth16 proof itself is verified by the existing ZK worker."""

from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .models import Issuer, VerificationRequest
from .registry import root_is_current
from .security import BASE_FIELD_SIZE, FIELD_SIZE
from .zk import ZKWorker

FieldStr = Field(pattern=r"^[0-9]{1,78}$")
N_PUBLIC_SIGNALS = 17
# Public outputs precede public inputs in Circom/snarkjs signal ordering.
SIG_NULLIFIER, SIG_CHALLENGE_BINDING = 0, 1
SIG_AX, SIG_AY, SIG_SCHEMA, SIG_ROOT, SIG_TIME = 2, 3, 4, 5, 6
SIG_LOWER, SIG_UPPER, SIG_SCOPE, SIG_CHALLENGE = 7, 11, 15, 16
CHALLENGE_DOMAIN_TAG = "987654321"


class Groth16Proof(BaseModel):
    pi_a: list[str] = Field(min_length=3, max_length=3)
    pi_b: list[list[str]] = Field(min_length=3, max_length=3)
    pi_c: list[str] = Field(min_length=3, max_length=3)
    protocol: str = Field(pattern="^groth16$")
    curve: str = Field(pattern="^bn128$")


class ProofIn(BaseModel):
    challenge: str = FieldStr
    proof: Groth16Proof
    public_signals: list[str] = Field(min_length=N_PUBLIC_SIGNALS, max_length=N_PUBLIC_SIGNALS)


class ProofRejected(Exception):
    """A proof that must not be accepted. `code` is a stable, generic reason."""

    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def check_shape(body: ProofIn) -> None:
    scalar_values = [*body.public_signals, body.challenge]
    coordinate_values = [
        *body.proof.pi_a,
        *body.proof.pi_c,
        *(x for pair in body.proof.pi_b for x in pair),
    ]
    for value in scalar_values:
        if not (
            isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 78
        ) or int(value) >= FIELD_SIZE:
            raise ProofRejected("malformed", "Malformed proof", 422)
    for value in coordinate_values:
        if not (
            isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 78
        ) or int(value) >= BASE_FIELD_SIZE:
            raise ProofRejected("malformed", "Malformed proof", 422)
    # Public signals/challenges use BN254 Fr; Groth16 point coordinates use
    # BN254 Fq. Keep the bounds distinct to avoid rejecting valid proof points.
    if any(len(pair) != 2 for pair in body.proof.pi_b):
        raise ProofRejected("malformed", "Malformed proof", 422)


def verify_presentation(
    db: Session,
    zk: ZKWorker,
    *,
    req: VerificationRequest,
    body: ProofIn,
    nonce: str,
    issued_time: int,
    lower: list[str],
    upper: list[str],
) -> str:
    """Returns the nullifier of a valid proof; raises ProofRejected otherwise."""
    issuer: Issuer = req.schema.issuer
    if issuer.status != "APPROVED":
        raise ProofRejected(
            "issuer_unavailable", "The issuing college is not currently approved", 409
        )
    signals = body.public_signals
    expected: dict[int, Any] = {
        SIG_AX: issuer.pubkey_ax,
        SIG_AY: issuer.pubkey_ay,
        SIG_SCHEMA: req.schema.schema_hash,
        SIG_TIME: str(issued_time),
        SIG_SCOPE: req.scope,
        SIG_CHALLENGE: nonce,
        SIG_CHALLENGE_BINDING: zk.poseidon([CHALLENGE_DOMAIN_TAG, nonce]),
    }
    for i in range(4):
        expected[SIG_LOWER + i] = lower[i]
        expected[SIG_UPPER + i] = upper[i]
    if any(signals[index] != value for index, value in expected.items()):
        raise ProofRejected("mismatch", "Proof does not match this verification request")
    # A revocation bumps the issuer's epoch, which retires every older registry root.
    if not root_is_current(db, issuer, signals[SIG_ROOT]):
        raise ProofRejected(
            "outdated_registry",
            "Proof was built against an outdated issuer registry - please try again",
        )
    if not zk.verify(signals, body.proof.model_dump()):
        raise ProofRejected("invalid_proof", "Proof is invalid")
    return signals[SIG_NULLIFIER]
