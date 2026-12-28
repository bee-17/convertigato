"""La firma: sacarla de una foto y ponerla en las páginas. Es una imagen, no una firma digital con certificado."""
import io

import pymupdf
from PIL import Image, ImageChops, ImageFilter, ImageOps

from .settings import DATA

KEPT = DATA / "firma.png"


def from_photo(image):
    """Quita el papel y sus sombras: queda solo el trazo, sobre fondo transparente."""
    image = ImageOps.exif_transpose(image)
    if "A" in image.mode:
        white = Image.new("RGBA", image.size, "white")
        white.alpha_composite(image.convert("RGBA"))
        image = white
    gray = image.convert("L")
    gray.thumbnail((1400, 1400))
    paper = gray.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(max(gray.size) / 40))  # cómo se vería la hoja sin firma
    ink = ImageChops.subtract(paper, gray)
    top = ink.getextrema()[1]
    if top < 40:  # no hay ningún trazo oscuro
        return None
    low, high = top * .28, top * .62
    alpha = ink.point([round(max(0, min(1, (n - low) / (high - low))) * 255) for n in range(256)])
    box = alpha.point(lambda n: 255 if n > 90 else 0).filter(ImageFilter.MedianFilter(5)).getbbox()
    if not box:
        return None
    edge = 8
    box = max(0, box[0] - edge), max(0, box[1] - edge), min(gray.width, box[2] + edge), min(gray.height, box[3] + edge)
    result = Image.new("RGBA", gray.size, (31, 45, 90, 255))
    result.putalpha(alpha)
    return result.crop(box)


def on_pdf(pdf, png, marks):
    """`marks`: [{page, box}] con posiciones de 0 a 1, como se ve la página."""
    xref = 0
    for mark in marks:
        page = pdf[mark["page"]]
        if not page.is_wrapped:
            page.wrap_contents()
        x0, y0, x1, y1 = mark["box"]
        shown = pymupdf.Rect(x0 * page.rect.width, y0 * page.rect.height, x1 * page.rect.width, y1 * page.rect.height)
        place = (shown * page.derotation_matrix).normalize()
        xref = page.insert_image(place, rotate=page.rotation, xref=xref) if xref else page.insert_image(place, stream=png, rotate=page.rotation)


def on_image(image, png, marks):
    image = image.convert("RGBA")
    with Image.open(io.BytesIO(png)) as mark_image:
        for mark in marks:
            x0, y0, x1, y1 = mark["box"]
            size = max(1, round((x1 - x0) * image.width)), max(1, round((y1 - y0) * image.height))
            layer = Image.new("RGBA", image.size)
            layer.paste(mark_image.convert("RGBA").resize(size, Image.LANCZOS), (round(x0 * image.width), round(y0 * image.height)))
            image.alpha_composite(layer)
    return image
