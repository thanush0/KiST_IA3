"""Create a clearly labelled local ProofPass demo dataset.

Run from the backend app container with:
  python -m app.scripts.seed_demo

This script is additive and idempotent for its reserved demo emails/domains.
It does not delete or overwrite existing users. Demo email verification is
simulated only; .test addresses cannot receive mail. Credential offers remain
unclaimed until students use the normal claim flow.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

from sqlalchemy import select

from app.db import new_session
from app.models import (
    User, Issuer, IssuerRoot, CollegeEmailDomain, MerchantProfile,
    CredentialSchema, Credential, VerificationRequest, AdminActionLog,
)
from app.security import hash_password, encrypt_secret, random_field_element
from app.zk import get_zk
from app.encoding import validate_fields, schema_hash, encode_attributes, validate_predicates
from app.invitations import create_invitation, claim_link

DEMO_PASSWORD = "DemoOnly-2026-ProofPass!"
NOW = datetime.now(timezone.utc)
RESULT = {
    "warning": (
        "DEMO ONLY. Reserved .test email addresses cannot receive mail. "
        "email_verified_at is simulated and does not prove mailbox ownership."
    ),
    "shared_demo_password": DEMO_PASSWORD,
    "colleges": [],
    "students": [],
    "merchants": [],
    "claim_links": [],
}


def key_parts():
    """Accept common worker publicKey encodings without guessing a fixed shape."""
    result = get_zk().keygen()
    private = result.get("privateKey") or result.get("private_key")
    public = result.get("publicKey") or result.get("public_key")
    x = y = None

    if isinstance(public, dict):
        x = public.get("x", public.get("ax", public.get("pubkey_ax")))
        y = public.get("y", public.get("ay", public.get("pubkey_ay")))
    elif isinstance(public, (list, tuple)) and len(public) >= 2:
        x, y = public[0], public[1]
    elif isinstance(public, str):
        # Some workers serialize the public key as JSON.
        try:
            parsed = json.loads(public)
            if isinstance(parsed, dict):
                x = parsed.get("x", parsed.get("ax"))
                y = parsed.get("y", parsed.get("ay"))
            elif isinstance(parsed, list) and len(parsed) >= 2:
                x, y = parsed[0], parsed[1]
        except (ValueError, TypeError):
            pass

    # Also accept a flat response shape.
    x = x if x is not None else result.get("pubkey_ax", result.get("publicKeyX"))
    y = y if y is not None else result.get("pubkey_ay", result.get("publicKeyY"))
    if not private or x is None or y is None:
        raise RuntimeError(
            "ZK worker returned an unsupported key format. Transaction cancelled; "
            f"response keys were {sorted(result.keys())}."
        )
    return str(x), str(y), str(private)


def add_admin_log(db, admin_id, action, target_type, target_id, detail):
    db.add(AdminActionLog(
        admin_id=admin_id, action=action, target_type=target_type,
        target_id=target_id, detail=detail,
    ))


def get_or_create_user(db, email, name, role):
    user = db.scalar(select(User).where(User.email == email))
    if user:
        if user.role != role:
            raise RuntimeError(f"{email} already exists with role {user.role}; stopping safely.")
        return user, False
    user = User(
        email=email, name=name, role=role,
        password_hash=hash_password(DEMO_PASSWORD),
        email_verified_at=NOW,  # simulated demo-only verification
    )
    db.add(user)
    db.flush()
    return user, True


def main():
    db = new_session()
    try:
        admin = db.scalar(
            select(User).where(User.role == "admin").order_by(User.created_at).limit(1)
        )
        if admin is None:
            raise RuntimeError(
                "No platform admin found. Create the admin using the project's "
                "app.cli create-admin command, then run this seed script again."
            )

        # Reuse up to ten existing approved issuers; never edit their identity/profile.
        issuers = db.scalars(
            select(Issuer).where(Issuer.status == "APPROVED").order_by(Issuer.created_at)
        ).all()[:10]

        # Add demo colleges to reach ten approved issuers.
        while len(issuers) < 10:
            n = len(issuers) + 1
            domain = f"college{n:02d}.proofpass-demo.test"
            email = f"admin@{domain}"
            if db.scalar(select(User.id).where(User.email == email)):
                raise RuntimeError(f"Reserved demo email already exists: {email}")
            if db.scalar(select(CollegeEmailDomain.id).where(CollegeEmailDomain.domain == domain)):
                raise RuntimeError(f"Reserved demo domain already exists: {domain}")

            ax, ay, private_key = key_parts()
            owner, _ = get_or_create_user(db, email, f"Demo College Admin {n:02d}", "college")
            issuer = Issuer(
                owner_id=owner.id,
                name=f"ProofPass Demo College {n:02d}",
                description="DEMO ONLY institution record; not a real college.",
                website=f"https://college{n:02d}.proofpass-demo.test",
                pubkey_ax=ax,
                pubkey_ay=ay,
                # Encryption is bound to the newly-created issuer UUID.
                encrypted_private_key="pending",
                tree_root=get_zk().merkle_root([]),
                status="APPROVED",
                status_reason="Approved for local demo dataset only",
                reviewed_by=admin.id,
                reviewed_at=NOW,
                email=email,
                address="Demo address - not a real institution",
                college_type="Other",
                affiliation="DEMO ONLY",
                accreditation="DEMO ONLY - no real accreditation claim",
                admin_name=f"Demo College Admin {n:02d}",
                admin_designation="Demo Administrator",
                contact_number="0000000000",
            )
            db.add(issuer)
            db.flush()
            issuer.encrypted_private_key = encrypt_secret(private_key, str(issuer.id))
            db.add(IssuerRoot(issuer_id=issuer.id, root=issuer.tree_root, epoch=0))
            db.add(CollegeEmailDomain(
                domain=domain, issuer_id=issuer.id, status="APPROVED",
                reviewed_by=admin.id, reviewed_at=NOW,
            ))
            add_admin_log(db, admin.id, "DEMO_SEED_APPROVE_COLLEGE",
                          "issuer", issuer.id, {"demo_only": True})
            issuers.append(issuer)
            RESULT["colleges"].append({"name": issuer.name, "email": email})

        # Give every issuer a reserved demo-only student domain.
        domains = []
        for index, issuer in enumerate(issuers, start=1):
            domain = f"college{index:02d}.proofpass-demo.test"
            row = db.scalar(select(CollegeEmailDomain).where(
                CollegeEmailDomain.domain == domain
            ))
            if row is not None:
                if row.issuer_id != issuer.id:
                    raise RuntimeError(f"Domain {domain} belongs to another issuer; stopping.")
            else:
                db.add(CollegeEmailDomain(
                    domain=domain, issuer_id=issuer.id, status="APPROVED",
                    reviewed_by=admin.id, reviewed_at=NOW,
                ))
                add_admin_log(db, admin.id, "DEMO_SEED_APPROVE_DOMAIN",
                              "issuer", issuer.id, {"domain": domain, "demo_only": True})
            domains.append(domain)

        # Shared schema definition; one schema per issuer.
        fields = validate_fields([
            {"name": "student_status", "label": "Student Status", "type": "string"},
            {"name": "enrollment_year", "label": "Enrollment Year", "type": "number"},
            {"name": "department", "label": "Department", "type": "string"},
            {"name": "is_full_time", "label": "Full Time Student", "type": "boolean"},
        ])
        schemas = []
        for issuer in issuers:
            schema = db.scalar(select(CredentialSchema).where(
                CredentialSchema.issuer_id == issuer.id,
                CredentialSchema.name == "Demo Student ID",
            ))
            if schema is None:
                schema = CredentialSchema(
                    issuer_id=issuer.id,
                    name="Demo Student ID",
                    description="DEMO ONLY student credential for local testing.",
                    fields=fields,
                    schema_hash=schema_hash(str(issuer.id), "Demo Student ID", fields),
                    active=True,
                )
                db.add(schema)
                db.flush()
            schemas.append(schema)

        # Add 30 new students; existing accounts are not modified.
        students = []
        for i, (issuer, domain) in enumerate(zip(issuers, domains), start=1):
            for j in range(1, 4):
                email = f"student{j:02d}@{domain}"
                user, created = get_or_create_user(
                    db, email, f"Demo Student {i:02d}-{j:02d}", "student"
                )
                if created:
                    user.issuer_id = issuer.id
                    RESULT["students"].append({
                        "name": user.name, "email": email, "college": issuer.name
                    })
                elif user.issuer_id != issuer.id:
                    raise RuntimeError(
                        f"{email} exists but is not associated with its demo issuer; stopping safely."
                    )
                students.append((issuer, schemas[i - 1], j, email))

        # Create real offered credentials and single-use invitation tokens.
        for issuer, schema, j, email in students:
            already = db.scalar(select(Credential.id).where(
                Credential.issuer_id == issuer.id,
                Credential.schema_id == schema.id,
                Credential.recipient == email,
            ).limit(1))
            if already:
                continue
            attributes, attr_values = encode_attributes(fields, {
                "student_status": "active",
                "enrollment_year": 2025 + (j % 2),
                "department": [
                    "Computer Science", "Information Technology", "Electronics"
                ][j - 1],
                "is_full_time": True,
            })
            cred = Credential(
                issuer_id=issuer.id, schema_id=schema.id, recipient=email,
                attributes=attributes, attr_values=attr_values,
                expiry=253402300799,
            )
            db.add(cred)
            db.flush()
            invitation, token = create_invitation(db, cred, email)
            # The reserved address cannot receive mail. Do not claim it was sent.
            invitation.delivery_status = "failed"
            RESULT["claim_links"].append({
                "college": issuer.name, "student_email": email,
                "credential_id": str(cred.id), "claim_url": claim_link(token),
                "delivery": "Not emailed; open this link manually for the local demo.",
            })

        # Ten demo merchants with approved local-demo profiles.
        categories = [
            "Retail", "Food & drink", "Software", "Education", "Travel",
            "Entertainment", "Other", "Retail", "Food & drink", "Software",
        ]
        merchants = []
        for i, category in enumerate(categories, start=1):
            email = f"merchant{i:02d}@proofpass-demo.test"
            user, created = get_or_create_user(
                db, email, f"Demo Merchant Owner {i:02d}", "merchant"
            )
            profile = db.scalar(select(MerchantProfile).where(
                MerchantProfile.owner_id == user.id
            ))
            if profile is None:
                profile = MerchantProfile(
                    owner_id=user.id,
                    business_name=f"ProofPass Demo Merchant {i:02d}",
                    description="DEMO ONLY merchant profile; not a real business.",
                    email=email,
                    website=f"https://merchant{i:02d}.proofpass-demo.test",
                    category=category,
                    status="APPROVED",
                    reviewed_by=admin.id,
                    reviewed_at=NOW,
                    student_discount_percent=10,
                )
                db.add(profile)
                db.flush()
                add_admin_log(db, admin.id, "DEMO_SEED_APPROVE_MERCHANT",
                              "merchant", profile.id, {"demo_only": True})
            merchants.append((user, profile))
            if created:
                RESULT["merchants"].append({
                    "business": profile.business_name, "email": email
                })

        # Create a verification request for each merchant and attach as shop rule.
        for index, (user, profile) in enumerate(merchants):
            schema = schemas[index % len(schemas)]
            rule = db.scalar(select(VerificationRequest).where(
                VerificationRequest.verifier_id == user.id,
                VerificationRequest.schema_id == schema.id,
                VerificationRequest.name == "Demo Student Eligibility",
            ))
            if rule is None:
                rule = VerificationRequest(
                    verifier_id=user.id, schema_id=schema.id,
                    name="Demo Student Eligibility",
                    description="DEMO ONLY rule for testing student credential verification.",
                    predicates=validate_predicates(schema.fields, []),
                    scope=random_field_element(), single_use=False, active=True,
                )
                db.add(rule)
                db.flush()
            profile.shop_rule_id = rule.id

        db.commit()
        print(json.dumps(RESULT, indent=2, default=str))
        print("DEMO SEED COMMITTED.", file=sys.stderr)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
