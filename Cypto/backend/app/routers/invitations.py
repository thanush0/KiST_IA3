from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..deps import Db
from ..invitations import status_of
from ..mailer import mask_email
from ..models import CredentialClaimInvitation
from ..security import token_hash

router = APIRouter(prefix="/api/invitations", tags=["invitations"])


class LookupIn(BaseModel):
    token: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


@router.post("/lookup")
def lookup(body: LookupIn, db: Db) -> dict[str, Any]:
    """Lets the claim page explain an invitation before anyone signs in.

    Reveals only the state, the college name, the expiry and a masked address - never
    attributes. The token travels in the body so it stays out of access logs.
    """
    inv = db.scalar(
        select(CredentialClaimInvitation).where(
            CredentialClaimInvitation.token_hash == token_hash(body.token)
        )
    )
    if inv is None:
        return {"state": "invalid"}
    state = status_of(inv)
    if state != "pending":
        return {"state": state}
    return {
        "state": "pending",
        "college": inv.issuer.name,
        "invited_email_hint": mask_email(inv.invited_email),
        "expires_at": inv.expires_at.isoformat(),
    }
