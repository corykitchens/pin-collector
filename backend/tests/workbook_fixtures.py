"""Builds a small seed workbook + photo folder for the import tests (no database needed)."""

from pathlib import Path

from openpyxl import Workbook
from PIL import Image

PIN_HEADER = ["id", "name", "description", "category", "themes", "artist", "acquisition_date",
              "location", "city", "country", "event", "display", "notes", "photos"]


def build(tmp: Path, pins: list[list] | None = None, photos: list[str] | None = None) -> tuple[Path, Path]:
    wb = Workbook()
    ws = wb.active
    ws.title = "Pins"
    ws.append(PIN_HEADER)
    for row in pins if pins is not None else [
        [None, "Puppy Dreams", "puppy in a cloud", "Animals", "Cute; Dog; Clouds", None, None,
         None, None, None, None, None, None, "img_001"],
        [None, "Fluffy Bee", None, "animals", "cute, Bee", "Cremechii", "2025-11",
         "Ghibli Museum", None, None, "Kumoricon 2024", "Banner 1", "gift", "img_002; img_003"],
        [None, "Mt Hood", None, "Travel", "Oregon", None, None,
         None, "Portland", "United States", None, None, None, None],
    ]:
        ws.append(row)

    ws = wb.create_sheet("Categories")
    ws.append(["name", "description", "pin_count"])
    ws.append(["Animals", "Real animals", 2])
    ws.append(["Travel", "Places", 1])
    ws.append(["Brands & Logos", "Logos", 0])
    ws.append(["Total categorised", None, 3])

    ws = wb.create_sheet("Themes")
    ws.append(["name", "description", "pin_count"])
    ws.append(["Cute", None, 2])
    ws.append(["Badgers", None, 0])

    ws = wb.create_sheet("Events")
    ws.append(["name", "start_date", "end_date", "location", "description", "pin_count"])
    ws.append(["Kumoricon 2024", "2024", None, "Portland, OR (to confirm)", "Anime convention", 0])
    ws.append(["Couve Con 2023", "2023-06-10", "2023-06-11", "Vancouver, WA", None, 0])

    ws = wb.create_sheet("Locations")
    ws.append(["name", "city", "region", "country", "description", "pin_count"])
    ws.append(["Ghibli Museum", "Mitaka", None, "Japan", None, 0])
    ws.append(["Portland", "Portland", "OR", "United States", None, 0])

    ws = wb.create_sheet("Artists")
    ws.append(["name", "type", "link", "notes", "pin_count"])
    ws.append(["Cremechii", "Artist", "https://cremechii.com", None, 0])
    ws.append(["Alum & Ink", "Artist", "alumandink.etsy.com", "great booth", 0])

    path = tmp / "seed.xlsx"
    wb.save(path)

    folder = tmp / "photos"
    folder.mkdir(exist_ok=True)
    for i, name in enumerate(photos if photos is not None else ["img_001.jpg", "IMG_002.JPG", "img_003.jpeg"]):
        Image.new("RGB", (640, 480), (40 * i, 120, 200)).save(folder / name, "JPEG")
    return path, folder
