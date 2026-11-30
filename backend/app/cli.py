"""Admin commands.

    python -m app.cli create-user --email you@example.com
    python -m app.cli reset-password
    python -m app.cli revoke-sessions
    python -m app.cli import-workbook seed.xlsx --photos ./pin-photos [--commit]
    python -m app.cli backup [--out backups/]
    python -m app.cli restore backups/pin-collection-2026-11-30-1200.zip
"""

import argparse
import faulthandler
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


def import_workbook(args: argparse.Namespace) -> int:
    """Seed / update the collection from the spreadsheet. Dry run unless --commit."""
    from sqlalchemy.engine import make_url

    from app.core.config import get_settings
    from app.services import seed_import, workbook
    from app.services.storage import get_storage

    plan = workbook.read_workbook(args.path, pin_sheet=args.sheet, include_unused=args.include_unused)
    files: dict | None = None
    if not args.no_photos and plan.photo_count:
        if not args.photos:
            print("This sheet lists photos: pass --photos <folder>, or --no-photos to import data only.")
            return 2
        files = workbook.find_photos(plan, args.photos)
        workbook.check_images(plan, files)

    print(f"Workbook: {args.path}  (sheet '{args.sheet}')")
    print(
        f"  {len(plan.pins)} pins, {plan.photo_count} photos, {len(plan.categories)} categories, "
        f"{len(plan.themes)} themes, {len(plan.artists)} artists, {len(plan.locations)} locations, "
        f"{len(plan.events)} events, {len(plan.displays)} displays"
    )
    for label, names in plan.skipped_unused.items():
        if names:
            print(f"  Skipping {len(names)} {label} no pin uses (--include-unused keeps them): {', '.join(names)}")
    warnings = [i for i in plan.issues if i.level == "warning"]
    if warnings:
        print(f"\n{len(warnings)} warning(s):")
        for issue in warnings:
            print(f"  {issue}")
    if plan.errors:
        print(f"\n{len(plan.errors)} error(s) — fix these and run again; nothing was imported:")
        for issue in plan.errors:
            print(f"  {issue}")
        return 1

    settings = get_settings()
    target = make_url(settings.database_url).render_as_string(hide_password=True)
    where = f"s3://{settings.s3_bucket}" if settings.storage_backend == "s3" else str(settings.media_root.resolve())
    print(f"\nDatabase: {target}\nImages:   {where}")

    storage = get_storage()
    say = lambda msg: print(msg, flush=True)  # noqa: E731
    with get_sessionmaker()() as db:
        print("Before:", ", ".join(f"{v} {k}" for k, v in seed_import.count_existing(db).items()))
        preview = seed_import.apply_plan(db, plan, files, dry_run=True)
        _print_result(preview, planned=True)
        if not args.commit:
            print("\nDry run: nothing was changed. Re-run with --commit to import.")
            return 0
        if not args.yes:
            answer = input(f"\nImport into {make_url(settings.database_url).host or 'local'}? Type 'yes': ")
            if answer.strip().lower() != "yes":
                print("Cancelled.")
                return 1
        from app.db.session import get_engine

        try:
            result = seed_import.run_import(
                db, plan, storage, files, max_edge=settings.max_image_edge, workers=args.workers, progress=say,
                # don't hold a remote connection idle through a long upload; reconnect afterwards
                before_upload=lambda: (db.close(), get_engine().dispose()),
            )
        except seed_import.ImportFailed as e:
            print(f"\nImport failed and was rolled back: {e}")
            return 1
        _print_result(result, planned=False)
        print("After: ", ", ".join(f"{v} {k}" for k, v in seed_import.count_existing(db).items()))
    print("\nDone.")
    return 0


def backup(out: str) -> int:
    from pathlib import Path

    from app.services import data_ops
    from app.services.storage import get_storage

    target = Path(out)
    with get_sessionmaker()() as db:
        plan = data_ops.plan_backup(db)
    if target.is_dir() or out.endswith("/"):
        target.mkdir(parents=True, exist_ok=True)
        target = target / plan.filename
    partial = target.with_suffix(".zip.part")
    print(f"Backing up {len(plan.data.get('pins', []))} pins and {len(plan.keys)} image files to {target}…")
    size = 0
    with partial.open("wb") as f:
        for chunk in data_ops.stream_backup(plan, get_storage()):
            f.write(chunk)
            size += len(chunk)
    partial.replace(target)  # only a complete backup gets the .zip name
    print(f"Done: {size / 1024**2:.1f} MB.")
    return 0


def restore(path: str, yes: bool) -> int:
    from sqlalchemy.engine import make_url

    from app.core.config import get_settings
    from app.services import data_ops
    from app.services.storage import get_storage

    settings = get_settings()
    host = make_url(settings.database_url).host or "local"
    if not yes:
        print(f"This REPLACES the entire collection in {host} with {path}. The account is kept.")
        if input("Type REPLACE to continue: ").strip() != "REPLACE":
            print("Cancelled.")
            return 1
    with get_sessionmaker()() as db, open(path, "rb") as f:
        try:
            r = data_ops.restore_backup(
                db, get_storage(), f, settings.max_restore_bytes, progress=lambda m: print(m, flush=True)
            )
        except data_ops.DataError as e:
            print(f"Restore failed; nothing was changed: {e.message}")
            return 1
    print(
        f"Restored {r.counts.get('pins', 0)} pins and {r.counts.get('pin_photos', 0)} photos "
        f"({r.files_written} files uploaded, {r.files_already_present} already there, {r.files_removed} removed)."
    )
    if r.missing_media:
        print(f"Warning: {r.missing_media} image file(s) referenced by the backup were not in it.")
    return 0


def _print_result(result, planned: bool) -> None:
    print("\nWould change:" if planned else "\nImported:")
    for kind, c in result.counts.items():
        print(f"  {kind:11} {c.created:4} new  {c.updated:4} updated  {c.unchanged:4} unchanged")
    uploaded = result.photos_planned if planned else result.photos_uploaded
    print(f"  {'photos':11} {uploaded:4} {'to upload' if planned else 'uploaded'}  {result.photos_skipped:4} already there")


def main(argv: list[str] | None = None) -> int:
    try:  # a native crash (SIGSEGV/SIGABRT) prints a traceback instead of dying silently
        faulthandler.enable()
    except (AttributeError, ValueError, OSError):  # stderr without a real file (e.g. captured in tests)
        pass
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create-user", help="Create the shared account")
    p.add_argument("--email", required=True)
    sub.add_parser("reset-password", help="Set a new password and sign out every device")
    sub.add_parser("revoke-sessions", help="Sign out every device")
    p = sub.add_parser("backup", help="Write a complete backup (.zip) of the collection")
    p.add_argument("--out", default="backups/", help="file or folder (default: backups/)")
    p = sub.add_parser("restore", help="Replace the collection with a backup (.zip)")
    p.add_argument("path")
    p.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    p = sub.add_parser("import-workbook", help="Import the seed spreadsheet + photos (dry run unless --commit)")
    p.add_argument("path", help=".xlsx file")
    p.add_argument("--photos", help="folder of photos named as in the photos column")
    p.add_argument("--sheet", default="Pins", help="tab holding the pins (default: Pins)")
    p.add_argument("--commit", action="store_true", help="actually write (otherwise a dry run)")
    p.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    p.add_argument("--no-photos", action="store_true", help="import data only")
    p.add_argument("--include-unused", action="store_true", help="also import categories/themes no pin uses")
    p.add_argument("--workers", type=int, default=2, help="photos processed in parallel (default 2)")

    args = parser.parse_args(argv)
    match args.command:
        case "create-user":
            return create_user(args.email)
        case "reset-password":
            return reset_password()
        case "revoke-sessions":
            return revoke_sessions()
        case "backup":
            return backup(args.out)
        case "restore":
            return restore(args.path, args.yes)
        case "import-workbook":
            return import_workbook(args)
    return 1


if __name__ == "__main__":
    sys.exit(main())
