"""Each issuer's credential registry: a Merkle tree whose leaves are credential
hashes in issuance order. Revoking a credential zeroes its leaf."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Credential, Issuer, IssuerRoot
from .zk import ZKWorker


def tree_leaves(db: Session, issuer_id: uuid.UUID) -> list[str]:
    rows = db.execute(
        select(Credential.leaf_index, Credential.cred_hash, Credential.status)
        .where(Credential.issuer_id == issuer_id, Credential.leaf_index.is_not(None))
        .order_by(Credential.leaf_index)
    ).all()
    leaves = ["0"] * len(rows)
    for index, cred_hash, status in rows:
        if status == "active":
            leaves[index] = cred_hash
    return leaves


def refresh_root(db: Session, issuer: Issuer, zk: ZKWorker) -> None:
    """Recomputes the root after an issuance or revocation and records it."""
    db.flush()
    issuer.tree_root = zk.merkle_root(tree_leaves(db, issuer.id))
    db.add(IssuerRoot(issuer_id=issuer.id, root=issuer.tree_root, epoch=issuer.revocation_epoch))


def root_is_current(db: Session, issuer: Issuer, root: str) -> bool:
    """A root is acceptable if no revocation happened since it was published."""
    return (
        db.scalar(
            select(IssuerRoot.id)
            .where(
                IssuerRoot.issuer_id == issuer.id,
                IssuerRoot.root == root,
                IssuerRoot.epoch == issuer.revocation_epoch,
            )
            .limit(1)
        )
        is not None
    )
