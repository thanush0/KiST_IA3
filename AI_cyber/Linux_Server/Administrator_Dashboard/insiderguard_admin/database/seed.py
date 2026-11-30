from sqlalchemy.orm import Session
from config import DEFAULT_CONFIG
from database.models import Role, Permission, SystemConfig
from utils.permissions import PERMISSIONS, ROLE_PERMISSIONS, ROLE_DESCRIPTIONS


def seed_defaults(db: Session):
    perms = {p.name: p for p in db.query(Permission).all()}
    for name in PERMISSIONS:
        if name not in perms:
            perms[name] = Permission(name=name)
            db.add(perms[name])
    db.flush()
    roles = {r.name: r for r in db.query(Role).all()}
    for rname, plist in ROLE_PERMISSIONS.items():
        role = roles.get(rname) or Role(name=rname, description=ROLE_DESCRIPTIONS[rname])
        role.permissions = [perms[p] for p in plist]
        db.add(role)
    existing = {c.key for c in db.query(SystemConfig).all()}
    for k, v in DEFAULT_CONFIG.items():
        if k not in existing:
            db.add(SystemConfig(key=k, value=v))
    db.commit()
