"""Create an administrator. Usage: IG_SECRET_KEY=... python scripts/create_admin.py --email a@lab.org --name "Ada" --role "Super Administrator"
Password is read from IG_ADMIN_PASSWORD or prompted (never passed on the command line)."""
import argparse, getpass, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.connection import init_db, SessionLocal
from database.models import Administrator, Role
from backend.security import hash_password, password_problems
from utils.permissions import ROLE_PERMISSIONS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True); ap.add_argument("--name", required=True)
    ap.add_argument("--role", default="Super Administrator", choices=list(ROLE_PERMISSIONS))
    a = ap.parse_args()
    pw = os.getenv("IG_ADMIN_PASSWORD") or getpass.getpass("Password: ")
    probs = password_problems(pw)
    if probs: sys.exit("Password too weak; needs: " + ", ".join(probs))
    init_db()
    with SessionLocal() as db:
        if db.query(Administrator).filter_by(email=a.email.lower()).first(): sys.exit("Administrator already exists")
        role = db.query(Role).filter_by(name=a.role).one()
        db.add(Administrator(email=a.email.lower(), full_name=a.name, password_hash=hash_password(pw), role_id=role.id))
        db.commit()
    print(f"Created {a.role}: {a.email}")


if __name__ == "__main__":
    main()
