"""Server-side administration commands.

Platform administrators cannot register through the API; the first one (and any
later ones) is provisioned here by someone with access to the server.

    python -m app.cli create-admin --email admin@example.org --name "Platform Admin"

The password is read from a hidden prompt, or from stdin with --password-stdin
(for automation) - it is never accepted as a command-line argument.
"""

import argparse
import getpass
import sys

from sqlalchemy import select

from .db import new_session
from .models import AdminActionLog, User
from .routers.auth import _clean_email, _clean_name
from .security import hash_password

MIN_ADMIN_PASSWORD = 12


def create_admin(email: str, name: str, password: str) -> str:
    try:
        email = _clean_email(email)
        name = _clean_name(name)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if len(password) < MIN_ADMIN_PASSWORD or len(password) > 128:
        raise SystemExit(f"Administrator passwords need {MIN_ADMIN_PASSWORD}-128 characters")
    with new_session() as db:
        if db.scalar(select(User.id).where(User.email == email)) is not None:
            raise SystemExit("An account with this email already exists")
        user = User(email=email, name=name, role="admin", password_hash=hash_password(password))
        db.add(user)
        db.flush()
        db.add(
            AdminActionLog(
                admin_id=user.id,
                action="admin.provisioned",
                target_type="user",
                target_id=user.id,
                detail={"email": email, "via": "cli"},
            )
        )
        db.commit()
        return str(user.id)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-admin", help="provision a platform administrator")
    create.add_argument("--email", required=True)
    create.add_argument("--name", required=True)
    create.add_argument("--password-stdin", action="store_true")
    args = parser.parse_args(argv)

    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Repeat password: ") != password:
            raise SystemExit("Passwords do not match")
    admin_id = create_admin(args.email, args.name, password)
    print(f"Created administrator {args.email} ({admin_id})")


if __name__ == "__main__":
    main()
