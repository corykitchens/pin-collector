"""Merging duplicate categories, themes and artists."""


def test_merge_category(client, make):
    brands = make.category("Brands")
    logos = client.post("/api/categories", json={"name": "Brands & Logos", "description": None}).json()
    client.patch(f"/api/categories/{brands['id']}", json={"description": "Company logos"})
    p1 = make.pin("A", category_id=brands["id"])
    p2 = make.pin("B", category_id=brands["id"])
    p3 = make.pin("C", category_id=logos["id"])

    r = client.post(f"/api/categories/{brands['id']}/merge", json={"into_id": logos["id"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["id"] == logos["id"] and body["moved_pins"] == 2 and body["pin_count"] == 3
    assert body["description"] == "Company logos"  # empty field filled from the source
    assert client.get(f"/api/categories/{brands['id']}").status_code == 404
    for p in (p1, p2, p3):
        assert client.get(f"/api/pins/{p['id']}").json()["category"]["id"] == logos["id"]


def test_merge_keeps_target_description(client, make):
    a = client.post("/api/categories", json={"name": "A", "description": "from A"}).json()
    b = client.post("/api/categories", json={"name": "B", "description": "keep B"}).json()
    body = client.post(f"/api/categories/{a['id']}/merge", json={"into_id": b["id"]}).json()
    assert body["description"] == "keep B" and body["moved_pins"] == 0


def test_merge_theme_dedupes_pins_tagged_with_both(client, make):
    cats, cat = make.theme("Cats"), make.theme("Cat")
    other = make.theme("Cute")
    both = make.pin("Both", theme_ids=[cats["id"], cat["id"], other["id"]])
    only = make.pin("Only plural", theme_ids=[cats["id"]])

    r = client.post(f"/api/themes/{cats['id']}/merge", json={"into_id": cat["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["moved_pins"] == 2 and r.json()["pin_count"] == 2
    assert sorted(t["name"] for t in client.get(f"/api/pins/{both['id']}").json()["themes"]) == ["Cat", "Cute"]
    assert [t["name"] for t in client.get(f"/api/pins/{only['id']}").json()["themes"]] == ["Cat"]
    assert client.get(f"/api/themes/{cats['id']}").status_code == 404


def test_merge_artist_moves_pins_and_links(client, make):
    src = client.post("/api/artists", json={
        "name": "Mika", "bio": "Portland illustrator", "links": [
            {"label": "Etsy", "url": "https://mika.etsy.com"},
            {"label": "Instagram", "url": "https://instagram.com/mika"},
        ],
    }).json()
    dst = client.post("/api/artists", json={
        "name": "Mika Studio", "personal_notes": "met at Fan Expo", "links": [
            {"label": "Shop", "url": "https://Mika.etsy.com/"},  # same site, different spelling
        ],
    }).json()
    pin = make.pin("Moon", artist_id=src["id"])

    r = client.post(f"/api/artists/{src['id']}/merge", json={"into_id": dst["id"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["moved_pins"] == 1 and body["pin_count"] == 1
    assert body["bio"] == "Portland illustrator" and body["personal_notes"] == "met at Fan Expo"
    assert [(link["label"], link["url"].rstrip("/")) for link in body["links"]] == [
        ("Shop", "https://mika.etsy.com"),  # target's own link kept; duplicate URL skipped
        ("Instagram", "https://instagram.com/mika"),
    ]
    assert [link["sort_order"] for link in body["links"]] == [0, 1]
    assert client.get(f"/api/pins/{pin['id']}").json()["artist"]["id"] == dst["id"]
    assert client.get(f"/api/artists/{src['id']}").status_code == 404
    # the source's name is free again
    assert client.post("/api/artists", json={"name": "Mika"}).status_code == 201


def test_merge_validation(client, make):
    a, b = make.category("A"), make.category("B")
    r = client.post(f"/api/categories/{a['id']}/merge", json={"into_id": a["id"]})
    assert r.status_code == 422 and "into_id" in r.json()["fields"]
    missing = "00000000-0000-0000-0000-000000000000"
    r = client.post(f"/api/categories/{a['id']}/merge", json={"into_id": missing})
    assert r.status_code == 404 and "into_id" in r.json()["fields"]
    assert client.post(f"/api/categories/{missing}/merge", json={"into_id": b["id"]}).status_code == 404
    artist = make.artist()
    r = client.post(f"/api/artists/{artist['id']}/merge", json={"into_id": artist["id"]})
    assert r.status_code == 422
