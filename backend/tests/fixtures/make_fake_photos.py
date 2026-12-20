# Draws the invented "board" photos in this folder (a JPEG, a PNG and an iPhone-style
# HEIC, then three more with one big readable chip each, for trying the Claude extension),
# so nothing here ever needs a real one. The chips and their markings are made up. Run it
# again only to change them:
#   .venv/bin/python tests/fixtures/make_fake_photos.py

from pathlib import Path

import pillow_heif
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
pillow_heif.register_heif_opener()


def fake_board(marking: str) -> Image.Image:
    image = Image.new("RGB", (1200, 900), (20, 110, 50))
    draw = ImageDraw.Draw(image)
    for i, (x, y) in enumerate([(150, 150), (600, 200), (300, 550), (800, 600)]):
        draw.rectangle([x, y, x + 200, y + 120], fill=(25, 25, 25), outline="white", width=3)
        draw.text((x + 20, y + 50), f"{marking}{i}", fill="white")
    return image


def readable_board(marking: str) -> Image.Image:
    """One chip with its marking in large clear text, the way a person would read it."""
    image = Image.new("RGB", (1200, 900), (20, 110, 50))
    draw = ImageDraw.Draw(image)
    draw.rectangle([150, 280, 1050, 620], fill=(25, 25, 25), outline="white", width=6)
    draw.ellipse([180, 310, 220, 350], outline="white", width=4)  # pin 1 dot
    draw.text((600, 450), marking, fill="white", font=ImageFont.load_default(size=68), anchor="mm")
    draw.text((150, 220), "U1", fill="white", font=ImageFont.load_default(size=60))
    return image


if __name__ == "__main__":
    fake_board("FAKE12").save(HERE / "fake-board.jpg", quality=85)
    fake_board("FAKE34").save(HERE / "fake-board.png")
    fake_board("FAKE56").save(HERE / "fake-board.heic", quality=70)
    for marking in ("FAKE-A4988", "FAKE-AMS1117", "FAKE-ATMEGA328"):
        readable_board(marking).save(HERE / f"fake-{marking.removeprefix('FAKE-').lower()}.jpg", quality=90)
