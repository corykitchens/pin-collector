"""Admin commands.

    python -m app.cli create-user --email you@example.com
    python -m app.cli reset-password
    python -m app.cli revoke-sessions
    python -m app.cli import-csv pins.csv --photos ./pin-photos [--commit]
"""

import argparse
import getpass
import sys

from sqlalchemy import delete, func, select

from app.core.security import hash_password
from app.db.session import get_sessionmaker
from app.models import User, UserSession

MIN_PASSWORD = 12


def _prompt_password() -> str:
    while True:
        pw = getpass.getpass("New password (12+ characters): ")
        if len(pw) < MIN_PASSWORD:
            print("Too short.")
            continue
        if pw != getpass.getpass("Repeat password: "):
            print("Passwords don't match.")
            continue
        return pw


def create_user(email: str) -> int:
    email = email.strip().lower()
    with get_sessionmaker()() as db:
        if db.scalar(select(func.count()).select_from(User)):
            print("An account already exists. This app uses one shared account; use reset-password instead.")
            return 1
        db.add(User(email=email, password_hash=hash_password(_prompt_password())))
        db.commit()
    print(f"Created account {email}.")
    return 0


def reset_password() -> int:
    with get_sessionmaker()() as db:
        user = db.scalar(select(User))
        if user is None:
            print("No account yet. Run create-user first.")
            return 1
        print(f"Resetting the password for {user.email}.")
        user.password_hash = hash_password(_prompt_password())
        db.execute(delete(UserSession).where(UserSession.user_id == user.id))
        db.commit()
    print("Password changed; all devices signed out.")
    return 0


def revoke_sessions() -> int:
    with get_sessionmaker()() as db:
        n = db.execute(delete(UserSession)).rowcount
        db.commit()
    print(f"Signed out {n} session(s).")
    return 0


def import_csv(path: str, photos: str | None, commit: bool) -> int:
    """TODO (requirements v4.1, 12.10): same columns as the CSV export plus `photos`;
    dry run by default; --commit is all-or-nothing; rows with `id` update existing pins."""
    print("import-csv is not implemented yet.")
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create-user", help="Create the shared account")
    p.add_argument("--email", required=True)
    sub.add_parser("reset-password", help="Set a new password and sign out every device")
    sub.add_parser("revoke-sessions", help="Sign out every device")
    p = sub.add_parser("import-csv", help="Import pins from CSV (dry run unless --commit)")
    p.add_argument("csv_path")
    p.add_argument("--photos")
    p.add_argument("--commit", action="store_true")

    args = parser.parse_args(argv)
    match args.command:
        case "create-user":
            return create_user(args.email)
        case "reset-password":
            return reset_password()
        case "revoke-sessions":
            return revoke_sessions()
        case "import-csv":
            return import_csv(args.csv_path, args.photos, args.commit)
    return 1


if __name__ == "__main__":
    sys.exit(main())
