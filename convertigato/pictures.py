"""Imágenes enteras dentro de un Word o de un PowerPoint."""
import io

import docx
import pptx
from docx.shared import Pt
from pptx.util import Emu, Inches


def packed(image):
    """PNG si tiene transparencia o pesa menos; si no, JPEG."""
    png, jpg = io.BytesIO(), io.BytesIO()
    if "A" in image.mode or "transparency" in image.info:
        image.convert("RGBA").save(png, "PNG")
        png.seek(0)
        return png
    image = image.convert("RGB")
    image.save(jpg, "JPEG", quality=92)
    if image.width * image.height < 6e6:  # en una foto grande el PNG siempre pierde
        image.save(png, "PNG")
        if png.tell() < jpg.tell() * 1.3:
            jpg = png
    jpg.seek(0)
    return jpg


def fit(width, height, wide, high):
    """El tamaño más grande que entra sin deformarse."""
    scale = min(wide / width, high / height)
    return width * scale, height * scale


def to_word(pictures, target):
    """`pictures`: (imagen, texto leído). La imagen queda entera y el texto debajo, para editarlo."""
    document = docx.Document()
    section = document.sections[0]
    wide = all(image.width > image.height * 1.3 for image, _ in pictures)
    section.page_width, section.page_height = (Pt(842), Pt(595)) if wide else (Pt(595), Pt(842))
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Pt(50)
    room = section.page_width.pt - 100, section.page_height.pt - 130
    for number, (image, text) in enumerate(pictures):
        if number:
            document.add_page_break()
        width, height = fit(image.width, image.height, min(room[0], image.width * .75), room[1])  # una captura chica no se agranda
        document.add_picture(packed(image), Pt(width), Pt(height))
        for line in text.splitlines():
            if line.strip():
                document.add_paragraph(line)
    document.save(target)


def to_slides(pictures, target, shape=None):
    """Una diapositiva por imagen. `shape`: ancho y alto de la página, si viene de un PDF."""
    deck = pptx.Presentation()
    width, height = fit(*shape, 13.333, 13.333) if shape else (13.333, 7.5)
    deck.slide_width, deck.slide_height = Inches(width), Inches(height)
    for image in pictures:
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        w, h = fit(image.width, image.height, deck.slide_width, deck.slide_height)
        slide.shapes.add_picture(packed(image), Emu(int((deck.slide_width - w) / 2)), Emu(int((deck.slide_height - h) / 2)), Emu(int(w)), Emu(int(h)))
    deck.save(target)
