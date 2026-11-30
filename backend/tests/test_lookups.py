def test_duplicate_name_returns_existing(client, make):
    artist = make.artist("Mika Studio")
    r = client.post("/api/artists", json={"name": "mika studio"})
    assert r.status_code == 409
    body = r.json()
    assert body["code"] == "name_taken" and body["existing"]["id"] == artist["id"]


def test_term_list_counts_and_delete_detaches(client, make):
    cat = make.category("Animals")
    make.category("Travel")
    pin = make.pin(category_id=cat["id"])

    items = client.get("/api/categories", params={"sort": "pin_count"}).json()["items"]
    assert [(c["name"], c["pin_count"]) for c in items] == [("Animals", 1), ("Travel", 0)]
    assert client.get(f"/api/categories/{cat['id']}/usage").json()["pins"] == 1

    assert client.delete(f"/api/categories/{cat['id']}").status_code == 204
    assert client.get(f"/api/pins/{pin['id']}").json()["category"] is None


def test_theme_delete_removes_association_only(client, make):
    theme = make.theme()
    pin = make.pin(theme_ids=[theme["id"]])
    client.delete(f"/api/themes/{theme['id']}")
    assert client.get(f"/api/pins/{pin['id']}").json()["themes"] == []


def test_artist_links(client, make):
    r = client.post(
        "/api/artists",
        json={"name": "Emiko", "links": [
            {"label": "Etsy", "url": "https://etsy.com/shop/emichan"},
            {"label": "Instagram", "url": "https://instagram.com/emichan"},
        ]},
    )
    artist = r.json()
    assert [link["label"] for link in artist["links"]] == ["Etsy", "Instagram"]

    r = client.put(f"/api/artists/{artist['id']}/links", json=[{"label": "Website", "url": "https://emiko.art"}])
    assert [link["label"] for link in r.json()] == ["Website"]
    assert client.get(f"/api/artists/{artist['id']}/usage").json() == {
        "pins": 0, "events": None, "indirect_pins": None, "links": 1,
    }


def test_location_usage_counts_indirect_pins(client, make):
    loc = make.location()
    ev = make.event(location_id=loc["id"])
    make.pin(name="direct", acquisition_location_id=loc["id"])
    make.pin(name="via event", event_id=ev["id"])
    usage = client.get(f"/api/locations/{loc['id']}/usage").json()
    assert usage == {"pins": 1, "events": 1, "indirect_pins": 1, "links": None}

    client.delete(f"/api/locations/{loc['id']}")
    assert client.get(f"/api/events/{ev['id']}").json()["location"] is None


def test_countries_us_first(client, make):
    make.location(name="Kanazawa Station", city="Kanazawa", country="Japan")
    assert client.get("/api/locations/countries").json() == ["United States", "Japan"]


def test_event_dates_validated(client, make):
    r = client.post("/api/events", json={"name": "Bad", "start_date": "2026-05-02", "end_date": "2026-05-01"})
    assert r.status_code == 422
    ev = make.event(start_date="2026-05-02")
    r = client.patch(f"/api/events/{ev['id']}", json={"end_date": "2026-05-01"})
    assert r.status_code == 422 and "end_date" in r.json()["fields"]
