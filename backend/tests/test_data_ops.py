"""CSV export, backup, restore and delete collection."""

import csv
import io
import json
import zipfile

import pytest

from app.services.storage import get_storage
from tests.conftest import jpeg_bytes


@pytest.fixture(autouse=True)
def empty_storage():
    get_storage().wipe()  # the media folder is shared by the whole test session
    yield


def upload(client, pin_id, color=(200, 80, 80)):
    r = client.post(
        f"/api/pins/{pin_id}/photos", files={"file": ("p.jpg", jpeg_bytes(color=color), "image/jpeg")}
    )
    assert r.status_code == 201, r.text
    return r.json()


def seed(client, make):
    cat = make.category("Animals")
    fox, moon = make.theme("Foxes"), make.theme("Moon")
    loc = make.location("Expo Center", city="Portland", country="United States")
    ev = make.event("Fan Expo 2023", location_id=loc["id"], start_date="2023-06-10")
    artist = make.artist("Mika Studio")
    r = client.put(f"/api/artists/{artist['id']}/links", json=[{"label": "Etsy", "url": "https://mika.etsy.com"}])
    assert r.status_code == 200, r.text
    a = make.pin(
        "Moon Rabbit", description="glow", category_id=cat["id"], theme_ids=[fox["id"], moon["id"]],
        artist_id=artist["id"], acquisition_date="2023-06-10", acquisition_location_id=loc["id"],
        event_id=ev["id"], personal_notes="=HYPERLINK(\"x\")",
    )
    b = make.pin("Sleepy Fox", theme_ids=[fox["id"]])
    upload(client, a["id"])
    upload(client, a["id"], color=(10, 200, 10))
    upload(client, b["id"])
    return a, b


def read_csv(r):
    assert r.content.startswith("﻿".encode())
    return list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))


def backup_zip(client) -> bytes:
    r = client.get("/api/backup")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/zip"
    assert "attachment" in r.headers["content-disposition"]
    return r.content


def restore(client, data: bytes, confirm="REPLACE"):
    return client.post(
        "/api/restore", files={"file": ("b.zip", data, "application/zip")}, data={"confirm": confirm}
    )


def snapshot(client):
    pins = client.get("/api/pins", params={"page_size": 100, "sort": "name"}).json()["items"]
    details = [client.get(f"/api/pins/{p['id']}").json() for p in pins]
    for d in details:
        d.pop("updated_at", None)
    return details


# --------------------------------------------------------------------------- CSV


def test_csv_export_all_and_filtered(client, make):
    a, b = seed(client, make)
    rows = read_csv(client.get("/api/export/pins.csv", params={"sort": "name"}))
    assert [r["name"] for r in rows] == ["Moon Rabbit", "Sleepy Fox"]
    moon = rows[0]
    assert moon["category"] == "Animals"
    assert moon["themes"] == "Foxes; Moon"
    assert (moon["artist"], moon["location"], moon["city"], moon["country"]) == (
        "Mika Studio", "Expo Center", "Portland", "United States"
    )
    assert (moon["event"], moon["acquisition_date"]) == ("Fan Expo 2023", "2023-06-10")
    assert "display" not in moon
    assert moon["photo_count"] == "2" and moon["id"] == a["id"]
    assert moon["notes"].startswith("'=")  # formula injection neutralised

    only_fox = read_csv(client.get("/api/export/pins.csv", params={"q": "sleepy"}))
    assert [r["id"] for r in only_fox] == [b["id"]]


def test_csv_requires_login(anon):
    assert anon.get("/api/export/pins.csv").status_code == 401


# --------------------------------------------------------------------------- backup


def test_backup_contents(client, make):
    seed(client, make)
    z = zipfile.ZipFile(io.BytesIO(backup_zip(client)))
    assert z.testzip() is None
    names = set(z.namelist())
    manifest = json.loads(z.read("manifest.json"))
    assert manifest["app"] == "pin-collector" and manifest["counts"]["pins"] == 2
    assert manifest["counts"]["pin_photos"] == 3 and manifest["missing_media"] == []
    assert manifest["media_count"] == 9  # 3 photos x (original, thumb, medium)
    assert {f"data/{t}.json" for t in manifest["counts"]} <= names
    assert "data/users.json" not in names and "data/sessions.json" not in names
    assert sum(n.startswith("media/pins/") for n in names) == 9
    photos = json.loads(z.read("data/pin_photos.json"))
    assert all(f"media/{p['storage_key']}" in names for p in photos)


def test_backup_reports_missing_files(client, make):
    a, _ = seed(client, make)
    key = client.get(f"/api/pins/{a['id']}").json()["photos"][0]["original_url"].removeprefix("/api/media/")
    get_storage().delete_many([key])
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(backup_zip(client))).read("manifest.json"))
    assert manifest["missing_media"] == [key]


# --------------------------------------------------------------------------- restore


def test_round_trip_after_delete(client, make):
    seed(client, make)
    before = snapshot(client)
    data = backup_zip(client)

    r = client.request("DELETE", "/api/collection", json={"confirm": "DELETE"})
    assert r.status_code == 200 and r.json() == {"pins_deleted": 2, "files_deleted": 9}
    assert client.get("/api/pins").json()["total"] == 0
    assert get_storage().list_keys() == set()
    assert client.get("/api/auth/me").status_code == 200  # account untouched

    r = restore(client, data)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["counts"]["pins"] == 2 and body["files_written"] == 9 and body["missing_media"] == 0
    assert snapshot(client) == before
    for p in before:
        for ph in p["photos"]:
            for url in (ph["thumb_url"], ph["medium_url"], ph["original_url"]):
                assert client.get(url).status_code == 200


def test_restore_over_live_data_replaces_and_cleans_up(client, make):
    seed(client, make)
    data = backup_zip(client)
    before = snapshot(client)

    extra = make.pin("Added later")
    upload(client, extra["id"])
    extra_keys = {k for k in get_storage().list_keys() if extra["id"] in k}
    assert len(extra_keys) == 3

    r = restore(client, data)
    assert r.status_code == 200, r.text
    assert r.json()["files_written"] == 0 and r.json()["files_already_present"] == 9
    assert r.json()["files_removed"] == 3
    assert snapshot(client) == before
    assert not extra_keys & get_storage().list_keys()


def test_restore_requires_confirmation(client, make):
    seed(client, make)
    r = restore(client, backup_zip(client), confirm="yes")
    assert r.status_code == 422 and r.json()["code"] == "confirmation_required"


def _rewrite(data: bytes, change) -> bytes:
    src = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as dst:
        files = {n: src.read(n) for n in src.namelist()}
        change(files)
        for n, b in files.items():
            dst.writestr(n, b)
    return out.getvalue()


def test_restore_rejects_bad_archives(client, make):
    seed(client, make)
    good = backup_zip(client)
    before = snapshot(client)

    def manifest(**changes):
        def apply(files):
            m = json.loads(files["manifest.json"])
            m.update(changes)
            files["manifest.json"] = json.dumps(m).encode()
        return apply

    cases = {
        "not a zip": b"hello",
        "wrong schema": _rewrite(good, manifest(schema_revision="9999")),
        "wrong app": _rewrite(good, manifest(app="other")),
        "path traversal": _rewrite(good, lambda f: f.__setitem__("media/../../etc/passwd", b"x")),
        "stray file": _rewrite(good, lambda f: f.__setitem__("notes.txt", b"x")),
        "no manifest": _rewrite(good, lambda f: f.pop("manifest.json")),
        "missing table": _rewrite(good, lambda f: f.pop("data/themes.json")),
        "bad column": _rewrite(good, lambda f: f.__setitem__("data/themes.json", b'[{"nope": 1}]')),
        "broken reference": _rewrite(
            good, lambda f: f.__setitem__("data/categories.json", b"[]")  # pins still point at a category
        ),
    }
    for label, data in cases.items():
        r = restore(client, data)
        assert r.status_code == 422, (label, r.text)
    assert snapshot(client) == before  # nothing changed by any failed attempt
    assert len(get_storage().list_keys()) == 9


def test_failed_restore_removes_new_files(client, make):
    seed(client, make)
    data = backup_zip(client)
    client.request("DELETE", "/api/collection", json={"confirm": "DELETE"})
    broken = _rewrite(data, lambda f: f.__setitem__("data/categories.json", b"[]"))
    assert restore(client, broken).status_code == 422
    assert get_storage().list_keys() == set()


def test_delete_requires_confirmation(client, make):
    seed(client, make)
    r = client.request("DELETE", "/api/collection", json={"confirm": "delete"})
    assert r.status_code == 422
    assert client.get("/api/pins").json()["total"] == 2


def test_restores_backup_from_before_displays_were_removed(client, make):
    """Backups made at schema 0001 carry display data; it's dropped on restore."""
    seed(client, make)
    before = snapshot(client)
    display_id = "11111111-1111-1111-1111-111111111111"

    def as_0001(files):
        m = json.loads(files["manifest.json"])
        m["schema_revision"] = "0001_initial_schema"
        files["manifest.json"] = json.dumps(m).encode()
        files["data/display_locations.json"] = json.dumps([{
            "id": display_id, "name": "Blue banner", "type": "Banner", "room": None, "description": None,
            "photo_key": None, "sort_order": 0,
            "created_at": "2026-11-30T00:00:00+00:00", "updated_at": "2026-11-30T00:00:00+00:00",
        }]).encode()
        pins = json.loads(files["data/pins.json"])
        for p in pins:
            p["display_location_id"] = display_id
        files["data/pins.json"] = json.dumps(pins).encode()

    old = _rewrite(backup_zip(client), as_0001)
    client.request("DELETE", "/api/collection", json={"confirm": "DELETE"})
    r = restore(client, old)
    assert r.status_code == 200, r.text
    assert snapshot(client) == before


def test_rejects_unknown_schema_revision(client, make):
    seed(client, make)

    def future(files):
        m = json.loads(files["manifest.json"])
        m["schema_revision"] = "9999_future"
        files["manifest.json"] = json.dumps(m).encode()

    r = restore(client, _rewrite(backup_zip(client), future))
    assert r.status_code == 422 and r.json()["code"] == "schema_mismatch"
