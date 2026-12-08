"""Draw the demo screenshots. The app and all its data are made up."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FOLDER = Path(__file__).parent


def text(draw, xy, value, size=24, fill="#22303c"):
    draw.text(xy, value, font=ImageFont.load_default(size), fill=fill)


def screen(name, title, button, rows):
    image = Image.new("RGB", (1600, 762), "#f7f9fa")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1600, 80), fill="#1f6f78")
    text(draw, (40, 22), "Book Club Manager (made-up app)", 30, "white")
    text(draw, (60, 120), title, 40)
    draw.rounded_rectangle((1300, 115, 1540, 175), 8, fill="#1f6f78")
    text(draw, (1335, 130), button, 26, "white")
    for i, (label, value) in enumerate(rows):
        y = 220 + i * 110
        draw.rounded_rectangle((60, y, 1540, y + 85), 8, fill="white", outline="#c5ced6", width=2)
        text(draw, (90, y + 26), label, 28, "#5b6b79")
        text(draw, (520, y + 26), value, 28)
    image.save(FOLDER / name)


screen("list.png", "Members", "Add member",
       [("Sam Sample", "Joined in March"), ("Erin Example", "Joined in May")])
screen("form.png", "New member", "Save",
       [("Name", "Terry Test"), ("Email", "terry@example.com"), ("Favourite book", "The Example Novel")])
