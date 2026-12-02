"""Generate PNG app icons matching the SurveySense SVG mark."""
from pathlib import Path

from PIL import Image, ImageDraw

icons = Path(__file__).resolve().parent.parent / "public" / "icons"
for size in (192, 512):
    scale = size / 64
    coords = lambda values: tuple(round(value * scale) for value in values)
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(coords((0, 0, 63, 63)), radius=round(19 * scale), fill="#c78368")
    draw.rounded_rectangle(coords((14, 13, 50, 51)), radius=round(7 * scale), outline="#fffdf9", width=round(3.2 * scale))
    for points, width in [([(21, 25), (24, 28), (29, 22)], 3), ([(34, 39), (34, 33)], 3.2), ([(40, 39), (40, 28)], 3.2), ([(46, 39), (46, 22)], 3.2), ([(21, 37), (27, 37)], 2.6), ([(21, 43), (27, 43)], 2.6)]:
        draw.line([coords(point) for point in points], fill="#fffdf9", width=round(width * scale), joint="curve")
    image.save(icons / f"surveysense-{size}.png")
