"""Bulk update and select-all ids."""

import uuid


def pin(client, pin_id):
    return client.get(f"/api/pins/{pin_id}").json()


def bulk(client, ids, **changes):
    return client.post("/api/pins/bulk-update", json={"pin_ids": [p["id"] for p in ids], "changes": changes})


def test_sets_fields_and_leaves_unsent_ones(client, make):
    artist, cat = make.artist("Mika"), make.category("Animals")
    ev = make.event("Kumoricon 2024")
    keep = make.location("Expo Center")
    a = make.pin("A", acquisition_location_id=keep["id"])
    b = make.pin("B")
    untouched = make.pin("C")

    r = bulk(client, [a, b], artist_id=artist["id"], category_id=cat["id"], event_id=ev["id"])
    assert r.status_code == 200, r.text
    assert r.json() == {"updated": 2}
    for p in (pin(client, a["id"]), pin(client, b["id"])):
        assert p["artist"]["name"] == "Mika" and p["category"]["name"] == "Animals" and p["event"]["name"] == "Kumoricon 2024"
    assert pin(client, a["id"])["acquisition_location"]["name"] == "Expo Center"  # not sent: unchanged
    assert pin(client, untouched["id"])["artist"] is None


def test_explicit_null_clears(client, make):
    artist = make.artist()
    a = make.pin("A", artist_id=artist["id"])
    assert bulk(client, [a], artist_id=None).status_code == 200
    assert pin(client, a["id"])["artist"] is None


def test_add_and_remove_themes(client, make):
    fox, cute, old = make.theme("Foxes"), make.theme("Cute"), make.theme("Old")
    a = make.pin("A", theme_ids=[fox["id"], old["id"]])  # already has Foxes: no duplicate
    b = make.pin("B")
    r = bulk(client, [a, b], add_theme_ids=[fox["id"], cute["id"]], remove_theme_ids=[old["id"]])
    assert r.status_code == 200, r.text
    assert sorted(t["name"] for t in pin(client, a["id"])["themes"]) == ["Cute", "Foxes"]
    assert sorted(t["name"] for t in pin(client, b["id"])["themes"]) == ["Cute", "Foxes"]


def test_all_or_nothing(client, make):
    artist = make.artist()
    a = make.pin("A")
    gone = {"id": str(uuid.uuid4())}
    r = bulk(client, [a, gone], artist_id=artist["id"])
    assert r.status_code == 422 and "pin_ids" in r.json()["fields"]
    assert pin(client, a["id"])["artist"] is None

    r = bulk(client, [a], artist_id=str(uuid.uuid4()))
    assert r.status_code == 422 and "artist_id" in r.json()["fields"]

    r = bulk(client, [a], add_theme_ids=[str(uuid.uuid4())])
    assert r.status_code == 422 and "add_theme_ids" in r.json()["fields"]


def test_rejects_empty_and_contradictory_changes(client, make):
    t = make.theme()
    a = make.pin("A")
    assert bulk(client, [a]).status_code == 422
    r = bulk(client, [a], add_theme_ids=[t["id"]], remove_theme_ids=[t["id"]])
    assert r.status_code == 422


def test_matching_ids_follow_filters_and_sort(client, make):
    artist = make.artist()
    make.pin("b one", artist_id=artist["id"])
    make.pin("a two", artist_id=artist["id"])
    make.pin("other")
    r = client.get("/api/pins/ids", params={"artist_id": artist["id"], "sort": "name"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 2
    names = [pin(client, i)["name"] for i in body["ids"]]
    assert names == ["a two", "b one"]
