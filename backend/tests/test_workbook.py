"""Workbook parsing and validation (pure; no database)."""

from datetime import date

from app.services.workbook import check_images, find_photos, parse_date, pin_uuid, read_workbook, split_list
from tests.workbook_fixtures import build


def messages(plan, level=None):
    return [i.message for i in plan.issues if level is None or i.level == level]


def test_reads_lookups_and_pins(tmp_path):
    path, _ = build(tmp_path)
    plan = read_workbook(path)

    assert [p.name for p in plan.pins] == ["Puppy Dreams", "Fluffy Bee", "Mt Hood"]
    puppy, bee, hood = plan.pins
    assert puppy.photos == ["img_001.jpg"]  # .jpg assumed
    assert bee.photos == ["img_002.jpg", "img_003.jpg"]
    assert bee.category == "animals"  # case-insensitive match to "Animals"
    assert bee.themes == ["cute", "bee"]  # commas and semicolons both split
    assert bee.acquisition_date == date(2025, 11, 1)  # month-only -> 1st
    assert (bee.artist, bee.location, bee.event) == ("cremechii", "ghibli museum", "kumoricon 2024")
    assert not hasattr(bee, "display")  # the sheet's display column is ignored
    assert hood.location == "portland"  # city used when location is blank
    assert hood.photos == []

    assert set(plan.categories) == {"animals", "travel"}  # unused + summary rows dropped
    assert plan.skipped_unused == {"categories": ["Brands & Logos"], "themes": ["Badgers"]}
    assert plan.categories["animals"].used == 2
    assert plan.themes["dog"].name == "Dog"
    assert plan.artists["alum & ink"].links == [("Etsy", "https://alumandink.etsy.com")]
    assert plan.artists["alum & ink"].notes == "great booth"

    kumo = plan.events["kumoricon 2024"]
    assert kumo.start_date is None and kumo.location == "portland"  # "(to confirm)" ignored for matching
    couve = plan.events["couve con 2023"]
    assert (couve.start_date, couve.end_date) == (date(2023, 6, 10), date(2023, 6, 11))
    assert couve.location is None and "Location: Vancouver, WA" in couve.description
    assert not plan.errors


def test_ids_are_stable(tmp_path):
    path, _ = build(tmp_path)
    a, b = read_workbook(path), read_workbook(path)
    assert [p.id for p in a.pins] == [p.id for p in b.pins]
    assert a.pins[0].id == pin_uuid("IMG_001.JPG", "anything")  # keyed on the photo, not the name


def test_include_unused(tmp_path):
    path, _ = build(tmp_path)
    plan = read_workbook(path, include_unused=True)
    assert "brands & logos" in plan.categories and "badgers" in plan.themes


def test_case_variants_merge_and_warn(tmp_path):
    path, _ = build(tmp_path, pins=[
        [None, "A", None, "Travel", "cat", None, None, None, None, None, None, None, None, "a"],
        [None, "B", None, "travel", "Cat; Cats", None, None, None, None, None, None, None, None, "b"],
    ], photos=["a.jpg", "b.jpg"])
    plan = read_workbook(path)
    assert plan.themes["cat"].name == "Cat"
    warnings = messages(plan, "warning")
    assert any("Cat / cat" in m for m in warnings)
    assert any("'Cat' and 'Cats'" in m for m in warnings)


def test_errors(tmp_path):
    path, _ = build(tmp_path, pins=[
        [None, None, "no name", "Travel", None, None, None, None, None, None, None, None, None, "a"],
        [None, "X", None, None, None, None, None, None, None, None, None, None, None, "a"],
        [None, "Y", None, None, None, None, None, None, None, None, None, None, None, "a"],
        [None, "Z" * 201, None, None, None, None, None, None, None, None, None, None, None, None],
    ], photos=["a.jpg"])
    plan = read_workbook(path)
    errs = messages(plan, "error")
    assert any("no name" in m for m in errs)
    assert any("also used on row" in m for m in errs)
    assert any("longer than 200" in m for m in errs)


def test_photos_found_case_insensitively_and_missing_reported(tmp_path):
    path, folder = build(tmp_path, photos=["img_001.jpg", "IMG_002.JPG", "stray.jpg"])
    plan = read_workbook(path)
    files = find_photos(plan, folder)
    assert files["img_002.jpg"].name == "IMG_002.JPG"
    assert any("img_003.jpg' not found" in m for m in messages(plan, "error"))
    assert any("stray.jpg" in m for m in messages(plan, "warning"))


def test_unreadable_image(tmp_path):
    path, folder = build(tmp_path)
    (folder / "img_001.jpg").write_bytes(b"not a jpeg")
    plan = read_workbook(path)
    check_images(plan, find_photos(plan, folder))
    assert any("img_001.jpg is not a readable image" in m for m in messages(plan, "error"))


def test_missing_sheet(tmp_path):
    path, _ = build(tmp_path)
    plan = read_workbook(path, pin_sheet="Nope")
    assert plan.errors and not plan.pins


def test_parse_date():
    assert parse_date("2025-03-04") == (date(2025, 3, 4), None)
    assert parse_date("3/4/2025") == (date(2025, 3, 4), None)
    assert parse_date("11/2025") == (date(2025, 11, 1), None)
    assert parse_date("Nov 2025") == (date(2025, 11, 1), None)
    assert parse_date(None) == (None, None)
    d, problem = parse_date(2022.0)
    assert d is None and "only a year" in problem
    d, problem = parse_date("someday")
    assert d is None and problem


def test_split_list():
    assert split_list("Ghibli, Spirited away; noface") == ["Ghibli", "Spirited away", "noface"]
    assert split_list(None) == []
