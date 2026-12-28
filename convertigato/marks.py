"""Lo que se escribe encima de las hojas: los números y la marca de agua."""
import io
import math
from functools import lru_cache
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont

FONTS = (Path("C:/Windows/Fonts/arialbd.ttf"), Path(__file__).parents[1] / "web" / "fonts" / "Fredoka.ttf")
STRENGTH = {"soft": 38, "medium": 66, "strong": 110}  # de 255
SIZE, EDGE = 11, 30  # letra del número y distancia al borde, en puntos


def number(page, text, place):
    """`place`: bottom, corner o top. Devuelve si ahí ya había algo escrito."""
    wide, high = page.rect.width, page.rect.height
    span = pymupdf.get_text_length(text, "helv", SIZE)
    x = (wide - span) / 2 if place == "bottom" else wide - EDGE * 1.6 - span
    y = EDGE + SIZE * .7 if place == "top" else high - EDGE
    taken = bool(page.get_text("text", clip=pymupdf.Rect(x - 3, y - SIZE, x + span + 3, y + 4) * page.derotation_matrix).strip())
    if not page.is_wrapped:
        page.wrap_contents()
    page.insert_text(pymupdf.Point(x, y) * page.derotation_matrix, text, fontsize=SIZE, fontname="helv", color=(.2, .2, .23), rotate=page.rotation)
    return taken


def font(size):
    return ImageFont.truetype(str(next(path for path in FONTS if path.exists())), max(6, round(size)))


@lru_cache(maxsize=8)
def layer(wide, high, text, look, strength):
    """La marca, transparente y del tamaño de la hoja (en píxeles)."""
    image, short = Image.new("RGBA", (wide, high), (92, 92, 104, 0)), min(wide, high)
    mask = Image.new("L", (wide, high))
    if look == "tiled":
        letter = font(short / 24)
        left, top, right, bottom = letter.getbbox(text)
        step_x, step_y = right - left + short / 9, short / 6.5
        side = math.ceil(math.hypot(wide, high))
        sheet = Image.new("L", (side, side))
        pen = ImageDraw.Draw(sheet)
        for row in range(math.ceil(side / step_y) + 1):
            x = -(row % 2) * step_x / 2
            while x < side:
                pen.text((x, row * step_y), text, 255, letter)
                x += step_x
        sheet = sheet.rotate(30, Image.BICUBIC)
        mask.paste(sheet.crop(((side - wide) // 2, (side - high) // 2, (side - wide) // 2 + wide, (side - high) // 2 + high)))
    else:
        angle = math.atan2(high, wide)
        trial = font(200)
        left, top, right, bottom = trial.getbbox(text)
        size = min(200 * .74 * math.hypot(wide, high) / (right - left), short * .24)
        letter = font(size)
        left, top, right, bottom = letter.getbbox(text)
        word = Image.new("L", (right - left + 8, bottom - top + 8))
        ImageDraw.Draw(word).text((4 - left, 4 - top), text, 255, letter)
        word = word.rotate(math.degrees(angle), Image.BICUBIC, expand=True)
        mask.paste(word, ((wide - word.width) // 2, (high - word.height) // 2))
    image.putalpha(mask.point(lambda n: n * STRENGTH[strength] // 255))
    return image


def on_image(image, text, look, strength):
    image = image.convert("RGBA")
    image.alpha_composite(layer(*image.size, text, look, strength))
    return image


def on_page(page, text, look, strength, used):
    """`used`: las marcas que ya están dentro del PDF, para no repetirlas."""
    if not page.is_wrapped:
        page.wrap_contents()
    scale = 1500 / max(page.rect.width, page.rect.height)
    size = max(1, round(page.rect.width * scale)), max(1, round(page.rect.height * scale))
    place = (page.rect * page.derotation_matrix).normalize()
    if size in used:
        page.insert_image(place, rotate=page.rotation, xref=used[size], keep_proportion=False)
        return
    buffer = io.BytesIO()
    layer(*size, text, look, strength).save(buffer, "PNG")
    used[size] = page.insert_image(place, stream=buffer.getvalue(), rotate=page.rotation, keep_proportion=False)
