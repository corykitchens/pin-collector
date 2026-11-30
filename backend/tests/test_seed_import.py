"""Workbook import against the database and local image storage."""

import pytest
from sqlalchemy import func, select

from app.cli import main
from app.models import Artist, Category, DisplayLocation, Event, Location, Pin, PinPhoto, Theme
from app.services.seed_import import ImportFailed, apply_plan, run_import
from app.services.storage import get_storage
from app.services.workbook import find_photos, read_workbook
from tests.workbook_fixtures import build


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def run(db, tmp_path, **kw):
    path, folder = build(tmp_path, **kw)
    plan = read_workbook(path)
    files = find_photos(plan, folder)
    assert not plan.errors, plan.errors
    return run_import(db, plan, get_storage(), files, workers=2), plan


def test_import_everything(db, tmp_path):
    result, plan = run(db, tmp_path)

    assert count(db, Pin) == 3
    assert count(db, PinPhoto) == 3
    assert result.photos_uploaded == 3
    assert {c.name for c in db.scalars(select(Category))} == {"Animals", "Travel"}
    assert {t.name for t in db.scalars(select(Theme))} == {"Cute", "Dog", "Clouds", "Bee", "Oregon"}

    bee = db.scalar(select(Pin).where(Pin.name == "Fluffy Bee"))
    assert bee.category.name == "Animals"
    assert bee.artist.name == "Cremechii" and [link.url for link in bee.artist.links] == ["https://cremechii.com"]
    assert bee.acquisition_location.name == "Ghibli Museum"
    assert bee.event.name == "Kumoricon 2024" and bee.event.location.name == "Portland"
    assert bee.display_location.name == "Banner 1" and bee.display_location.type == "Banner"
    assert bee.personal_notes == "gift"
    assert [(p.original_filename, p.is_primary, p.sort_order) for p in bee.photos] == [
        ("img_002.jpg", True, 0), ("img_003.jpg", False, 1)
    ]
    storage = get_storage()
    for photo in bee.photos:
        folder = photo.storage_key.rsplit("/", 1)[0]
        assert folder.startswith(f"pins/{bee.id}/{photo.id}")
        for name in ("original.jpg", "thumb.webp", "medium.webp"):
            assert storage.open(f"{folder}/{name}") is not None

    hood = db.scalar(select(Pin).where(Pin.name == "Mt Hood"))
    assert hood.photos == [] and hood.acquisition_location.name == "Portland"
    assert count(db, Artist) == 2 and count(db, Location) == 2 and count(db, Event) == 2


def test_rerun_is_idempotent(db, tmp_path):
    run(db, tmp_path)
    result, _ = run(db, tmp_path)
    assert count(db, Pin) == 3 and count(db, PinPhoto) == 3
    assert result.photos_uploaded == 0 and result.photos_skipped == 3
    assert result.counts["pins"].created == 0 and result.counts["pins"].updated == 0


def test_rerun_fills_in_links_and_keeps_app_edits(db, tmp_path):
    run(db, tmp_path)
    puppy = db.scalar(select(Pin).where(Pin.name == "Puppy Dreams"))
    puppy.personal_notes = "typed in the app"
    db.commit()

    # Later: the event and artist columns get filled in; notes cell is still blank.
    result, _ = run(db, tmp_path, pins=[
        [None, "Puppy Dreams", "puppy in a cloud", "Animals", "Cute; Dog", "Alum & Ink", "2024-10-12",
         None, None, None, "Kumoricon 2024", None, None, "img_001"],
    ], photos=["img_001.jpg"])
    db.expire_all()
    puppy = db.scalar(select(Pin).where(Pin.name == "Puppy Dreams"))
    assert puppy.artist.name == "Alum & Ink" and puppy.event.name == "Kumoricon 2024"
    assert {t.name for t in puppy.themes} == {"Cute", "Dog"}  # themes cell replaces
    assert puppy.personal_notes == "typed in the app"  # blank cell doesn't clear
    assert len(puppy.photos) == 1
    assert result.counts["pins"].updated == 1


def test_matches_pin_created_in_app_by_name(db, tmp_path):
    db.add(Pin(name="puppy dreams"))
    db.commit()
    run(db, tmp_path)
    assert db.scalar(select(func.count()).select_from(Pin).where(func.lower(Pin.name) == "puppy dreams")) == 1


def test_dry_run_changes_nothing(db, tmp_path):
    path, folder = build(tmp_path)
    plan = read_workbook(path)
    result = apply_plan(db, plan, find_photos(plan, folder), dry_run=True)
    assert result.counts["pins"].created == 3 and result.photos_planned == 3
    assert count(db, Pin) == 0 and count(db, Category) == 0 and count(db, DisplayLocation) == 0


def test_failure_rolls_back_and_removes_uploads(db, tmp_path):
    path, folder = build(tmp_path)
    plan = read_workbook(path)
    real = get_storage()

    class Flaky:
        def __init__(self):
            self.puts, self.deleted = [], []

        def put(self, key, data, ctype):
            if len(self.puts) >= 4:
                raise RuntimeError("network down")
            self.puts.append(key)
            real.put(key, data, ctype)

        def delete_many(self, keys):
            self.deleted.extend(keys)
            real.delete_many(keys)

    flaky = Flaky()
    with pytest.raises(ImportFailed):
        run_import(db, plan, flaky, find_photos(plan, folder), workers=1)
    assert count(db, Pin) == 0 and count(db, PinPhoto) == 0
    assert set(flaky.puts) <= set(flaky.deleted)
    assert all(real.open(k) is None for k in flaky.puts)


def test_cli_dry_run_then_commit(db, tmp_path, capsys):
    path, folder = build(tmp_path)
    assert main(["import-workbook", str(path), "--photos", str(folder)]) == 0
    assert "Dry run" in capsys.readouterr().out
    assert count(db, Pin) == 0

    assert main(["import-workbook", str(path), "--photos", str(folder), "--commit", "--yes"]) == 0
    assert count(db, Pin) == 3 and count(db, PinPhoto) == 3


def test_cli_refuses_with_errors(db, tmp_path, capsys):
    path, folder = build(tmp_path, photos=["img_001.jpg"])  # two photos missing
    assert main(["import-workbook", str(path), "--photos", str(folder), "--commit", "--yes"]) == 1
    assert "nothing was imported" in capsys.readouterr().out
    assert count(db, Pin) == 0


def test_cli_data_only(db, tmp_path):
    path, _ = build(tmp_path)
    assert main(["import-workbook", str(path), "--no-photos", "--commit", "--yes"]) == 0
    assert count(db, Pin) == 3 and count(db, PinPhoto) == 0


def test_database_failure_after_upload_removes_files(db, tmp_path, monkeypatch):
    path, folder = build(tmp_path)
    plan = read_workbook(path)
    storage = get_storage()
    import app.services.seed_import as si

    real_apply = si.apply_plan

    def failing_apply(db, plan, files, photos=None, dry_run=False):
        if not dry_run:
            raise RuntimeError("connection lost")
        return real_apply(db, plan, files, photos=photos, dry_run=dry_run)

    monkeypatch.setattr(si, "apply_plan", failing_apply)
    keys = []
    monkeypatch.setattr(si, "delete_uploads", lambda st, k, progress=None: (keys.extend(k), st.delete_many(k)))
    with pytest.raises(RuntimeError):
        si.run_import(db, plan, storage, find_photos(plan, folder))
    assert len(keys) == 9 and all(storage.open(k) is None for k in keys)
    assert count(db, Pin) == 0
