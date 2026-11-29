import uuid


def ids(page):
    return [p["name"] for p in page["items"]]


def test_create_and_read_pin(client, make):
    cat, theme, artist = make.category(), make.theme(), make.artist()
    loc = make.location()
    ev = make.event(location_id=loc["id"])
    disp = make.display()
    pin = make.pin(
        name="Fox Pin",
        category_id=cat["id"],
        theme_ids=[theme["id"]],
        artist_id=artist["id"],
        event_id=ev["id"],
        display_location_id=disp["id"],
        acquisition_date="2023-08-15",
        personal_notes="From the artist's booth",
    )
    assert pin["artist"]["name"] == "Mika Studio"
    assert pin["category"]["name"] == "Animals"
    assert [t["name"] for t in pin["themes"]] == ["Foxes"]
    assert pin["event"]["location"]["city"] == "Portland"
    assert pin["display_location"]["name"] == "Blue banner"
    assert pin["primary_photo"] is None and pin["photos"] == []

    detail = client.get(f"/api/pins/{pin['id']}").json()
    assert detail["personal_notes"] == "From the artist's booth"


def test_unknown_reference_names_the_field(client):
    r = client.post("/api/pins", json={"name": "X", "artist_id": str(uuid.uuid4())})
    assert r.status_code == 422
    assert r.json()["fields"] == {"artist_id": "Artist not found"}


def test_blank_name_rejected(client):
    r = client.post("/api/pins", json={"name": "   "})
    assert r.status_code == 422 and "name" in r.json()["fields"]


def test_create_with_client_id_is_idempotent(client):
    pid = str(uuid.uuid4())
    r1 = client.post("/api/pins", json={"id": pid, "name": "Retry me"})
    r2 = client.post("/api/pins", json={"id": pid, "name": "Retry me"})
    assert (r1.status_code, r2.status_code) == (201, 200)
    assert client.get("/api/pins").json()["total"] == 1


def test_patch_semantics(client, make):
    artist, t1, t2 = make.artist(), make.theme("Foxes"), make.theme("Woodland")
    pin = make.pin(artist_id=artist["id"], theme_ids=[t1["id"]], description="keep me")

    r = client.patch(f"/api/pins/{pin['id']}", json={})
    assert r.json()["artist"]["id"] == artist["id"] and r.json()["description"] == "keep me"

    r = client.patch(f"/api/pins/{pin['id']}", json={"artist_id": None, "theme_ids": [t2["id"]]})
    body = r.json()
    assert body["artist"] is None
    assert [t["name"] for t in body["themes"]] == ["Woodland"]
    assert body["description"] == "keep me"

    assert client.patch(f"/api/pins/{pin['id']}", json={"name": None}).status_code == 422


def test_delete_pin(client, make):
    pin = make.pin()
    assert client.delete(f"/api/pins/{pin['id']}").status_code == 204
    assert client.get(f"/api/pins/{pin['id']}").status_code == 404


def test_search_matches_every_word_anywhere(client, make):
    artist = make.artist("Mika Studio")
    loc = make.location(name="Expo Center", city="Portland")
    make.pin(name="Fox", artist_id=artist["id"], acquisition_location_id=loc["id"])
    make.pin(name="Fox", artist_id=artist["id"])
    make.pin(name="Cat")

    assert ids(client.get("/api/pins", params={"q": "fox portland"}).json()) == ["Fox"]
    assert len(client.get("/api/pins", params={"q": "mika"}).json()["items"]) == 2
    assert client.get("/api/pins", params={"q": "100%"}).json()["total"] == 0  # % is escaped


def test_theme_any_and_all(client, make):
    fox, wood = make.theme("Foxes"), make.theme("Woodland")
    make.pin(name="Both", theme_ids=[fox["id"], wood["id"]])
    make.pin(name="FoxOnly", theme_ids=[fox["id"]])
    params = [("theme_id", fox["id"]), ("theme_id", wood["id"])]

    any_ = client.get("/api/pins", params=params).json()
    assert sorted(ids(any_)) == ["Both", "FoxOnly"]
    all_ = client.get("/api/pins", params=params + [("theme_match", "all")]).json()
    assert ids(all_) == ["Both"]


def test_location_filter_falls_back_to_event_location(client, make):
    seattle = make.location(name="Convention Center", city="Seattle")
    ev = make.event(name="Sakura-Con 2026", location_id=seattle["id"])
    make.pin(name="Via event", event_id=ev["id"])
    make.pin(name="Direct", acquisition_location_id=seattle["id"])
    make.pin(name="Elsewhere")
    r = client.get("/api/pins", params={"location_id": seattle["id"]}).json()
    assert sorted(ids(r)) == ["Direct", "Via event"]


def test_cleanup_filters_and_sorting(client, make):
    artist, disp = make.artist(), make.display()
    make.pin(name="b assigned", artist_id=artist["id"], display_location_id=disp["id"])
    make.pin(name="A loose")

    assert ids(client.get("/api/pins", params={"no_artist": True}).json()) == ["A loose"]
    assert ids(client.get("/api/pins", params={"unassigned": True}).json()) == ["A loose"]
    assert client.get("/api/pins", params={"needs_photo": True}).json()["total"] == 2
    assert ids(client.get("/api/pins", params={"sort": "name"}).json()) == ["A loose", "b assigned"]
    assert ids(client.get("/api/pins", params={"sort": "artist"}).json()) == ["b assigned", "A loose"]
    assert ids(client.get("/api/pins").json()) == ["A loose", "b assigned"]  # recent first


def test_pagination(client, make):
    for i in range(5):
        make.pin(name=f"Pin {i}")
    page = client.get("/api/pins", params={"page_size": 2, "page": 3}).json()
    assert page["total"] == 5 and len(page["items"]) == 1


def test_similar_names(client, make):
    pin = make.pin(name="Moon Rabbit")
    make.pin(name="Cloud Dragon")
    r = client.get("/api/pins/similar", params={"name": "Moon Rabit"}).json()
    assert [p["name"] for p in r] == ["Moon Rabbit"]
    r = client.get("/api/pins/similar", params={"name": "Moon Rabbit", "exclude_id": pin["id"]}).json()
    assert r == []


def test_not_implemented_endpoints_return_501(client):
    r = client.post("/api/pins/bulk-update", json={"pin_ids": [str(uuid.uuid4())], "changes": {}})
    assert r.status_code == 501 and r.json()["code"] == "not_implemented"
