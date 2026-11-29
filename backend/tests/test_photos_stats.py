import io

from PIL import Image

from tests.conftest import jpeg_bytes


def upload(client, pin_id, data=None, name="photo.jpg", **form):
    files = {"file": (name, data or jpeg_bytes(), "image/jpeg")}
    return client.post(f"/api/pins/{pin_id}/photos", files=files, data=form)


def test_photo_lifecycle(client, make):
    pin = make.pin()
    first = upload(client, pin["id"])
    assert first.status_code == 201, first.text
    first = first.json()
    assert first["is_primary"] is True and first["sort_order"] == 0

    second = upload(client, pin["id"], jpeg_bytes(color=(10, 200, 10))).json()
    assert second["is_primary"] is False and second["sort_order"] == 1

    # thumbnails are served behind the login, cacheable forever
    r = client.get(first["thumb_url"])
    assert r.status_code == 200 and r.headers["cache-control"].endswith("immutable")
    assert max(Image.open(io.BytesIO(r.content)).size) == 400

    assert client.patch(f"/api/pins/{pin['id']}/photos/{second['id']}", json={"is_primary": True}).json()["is_primary"]
    detail = client.get(f"/api/pins/{pin['id']}").json()
    assert detail["primary_photo"]["id"] == second["id"]

    r = client.put(f"/api/pins/{pin['id']}/photos/order", json={"photo_ids": [second["id"], first["id"]]})
    assert [p["id"] for p in r.json()] == [second["id"], first["id"]]
    bad = client.put(f"/api/pins/{pin['id']}/photos/order", json={"photo_ids": [second["id"]]})
    assert bad.status_code == 422

    # deleting the primary promotes the next photo
    assert client.delete(f"/api/pins/{pin['id']}/photos/{second['id']}").status_code == 204
    detail = client.get(f"/api/pins/{pin['id']}").json()
    assert detail["primary_photo"]["id"] == first["id"]
    assert client.get(second["thumb_url"]).status_code == 404  # file removed


def test_make_primary_on_upload(client, make):
    pin = make.pin()
    upload(client, pin["id"])
    third = upload(client, pin["id"], make_primary="true").json()
    assert third["is_primary"] is True
    photos = client.get(f"/api/pins/{pin['id']}").json()["photos"]
    assert sum(p["is_primary"] for p in photos) == 1


def test_rejects_unsupported_and_corrupt_files(client, make):
    pin = make.pin()
    gif = io.BytesIO()
    Image.new("RGB", (20, 20)).save(gif, "GIF")
    r = upload(client, pin["id"], gif.getvalue(), name="x.gif")
    assert r.status_code == 415 and r.json()["code"] == "unsupported_type"
    r = upload(client, pin["id"], b"definitely not an image")
    assert r.status_code == 422


def test_media_requires_login(anon, client, make):
    pin = make.pin()
    photo = upload(client, pin["id"]).json()
    client.post("/api/auth/logout")
    assert anon.get(photo["thumb_url"]).status_code == 401


def test_deleting_pin_removes_files(client, make):
    pin = make.pin()
    photo = upload(client, pin["id"]).json()
    client.delete(f"/api/pins/{pin['id']}")
    assert client.get(photo["original_url"]).status_code == 404


def test_stats(client, make):
    animals, travel = make.category("Animals"), make.category("Travel")
    fox, japan = make.theme("Foxes"), make.theme("Japan")
    artist, disp = make.artist(), make.display()
    make.pin(name="a", category_id=animals["id"], theme_ids=[fox["id"], japan["id"]], artist_id=artist["id"],
             display_location_id=disp["id"])
    make.pin(name="b", category_id=animals["id"], theme_ids=[fox["id"]])
    make.pin(name="c", category_id=travel["id"])
    make.pin(name="d")

    s = client.get("/api/stats/summary").json()
    assert s["total_pins"] == 4 and s["added_this_month"] == 4
    assert s["artists"] == 1 and s["pins_without_artist"] == 3
    assert s["categories_in_use"] == 2 and s["themes_in_use"] == 2
    assert s["pins_displayed"] == 1 and s["unassigned_pins"] == 3 and s["pins_needing_photo"] == 4

    d = client.get("/api/stats/distribution", params={"by": "category"}).json()
    assert d["sums_to_total"] is True
    assert [(b["label"], b["count"]) for b in d["buckets"]] == [("Animals", 2), ("No category", 1), ("Travel", 1)]
    assert sum(b["count"] for b in d["buckets"]) == d["total_pins"]

    d = client.get("/api/stats/distribution", params={"by": "theme", "limit": 1}).json()
    assert d["sums_to_total"] is False
    assert [(b["label"], b["count"], b["is_other"]) for b in d["buckets"]] == [("Foxes", 2, False), ("Other", 1, True)]

    usage = client.get("/api/storage/usage").json()
    assert usage["pin_photo_count"] == 0
