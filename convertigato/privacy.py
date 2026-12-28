"""Tapar datos personales: buscarlos, marcarlos y borrarlos de verdad (no solo ponerles algo encima)."""
import re
import unicodedata
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageOps

from . import ocr

DARK, PAW = (31, 59, 53), (201, 234, 219)
PATTERNS = {
    "email": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    "dni": re.compile(r"(?<![\w/=.,-])\d{8}(?![\w-])"),
    "phone": re.compile(r"(?<![\w/=.-])(?:\+?51[\s-]?)?9\d{2}[\s-]?\d{3}[\s-]?\d{3}(?!\d)"),
}
TOES = ((-.62, -.05, .2, .27), (-.23, -.5, .2, .29), (.23, -.5, .2, .29), (.62, -.05, .2, .27), (0, .42, .52, .42))


def opaque(image):
    """Lo transparente se ve blanco, no negro."""
    if "A" not in image.mode and "transparency" not in image.info:
        return image.convert("RGB")
    white = Image.new("RGBA", image.size, "white")
    white.alpha_composite(image.convert("RGBA"))
    return white.convert("RGB")


def plain(text):
    """Sin tildes ni mayúsculas ni signos alrededor, para comparar nombres."""
    text = unicodedata.normalize("NFD", text.lower())
    return re.sub(r"^\W+|\W+$", "", "".join(c for c in text if not unicodedata.combining(c)))


class Paper:
    """Un PDF o una imagen que se está revisando. Las posiciones van de 0 a 1, como se ve la página."""

    def __init__(self, path, lang="es"):
        self.path, self.lang, self._words = Path(path), lang, {}
        self.pdf = pymupdf.open(path) if self.path.suffix.lower() == ".pdf" else None
        self.count = len(self.pdf) if self.pdf else 1

    def close(self):
        if self.pdf:
            self.pdf.close()

    def image(self, number, width=1100):
        if self.pdf:
            page = self.pdf[number]
            picture = page.get_pixmap(matrix=pymupdf.Matrix(width / page.rect.width, width / page.rect.width))
            return Image.frombytes("RGB", (picture.width, picture.height), picture.samples)
        with Image.open(self.path) as image:
            return opaque(ImageOps.exif_transpose(image))

    def words(self, number):
        """[(x0, y0, x1, y1, texto, renglón)] de la página, incluido lo que está dentro de imágenes."""
        if number in self._words:
            return self._words[number]
        found = []
        if self.pdf:
            page = self.pdf[number]
            wide, high = page.rect.width, page.rect.height
            for x0, y0, x1, y1, text, block, line, _ in page.get_text("words"):
                box = pymupdf.Rect(x0, y0, x1, y1) * page.rotation_matrix
                found.append((box.x0 / wide, box.y0 / high, box.x1 / wide, box.y1 / high, text, (block, line)))
            if page.get_image_info():
                found += self._read(ocr.page_image(page), found)
        else:
            found = self._read(self.image(0).convert("L"), [])
        self._words[number] = found
        return found

    def _read(self, image, known):
        try:
            scale = min(1, ocr.LONGEST / max(image.size))
            if scale < 1:
                image = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
            words, _ = ocr.recognize(image, self.lang)
        except ocr.Unavailable:
            return []
        fresh = []
        for word in words:
            x, y = (word.x0 + word.x1) / 2 / image.width, (word.y0 + word.y1) / 2 / image.height
            if not any(box[0] <= x <= box[2] and box[1] <= y <= box[3] for box in known):
                fresh.append((word.x0 / image.width, word.y0 / image.height, word.x1 / image.width, word.y1 / image.height, word.text, ("ocr", word.line)))
        return fresh

    def find(self, terms, kinds):
        """Dónde aparecen esos textos y esos tipos de dato: [{page, box, text}]."""
        spots = []
        wanted = [[part for part in map(plain, term.split()) if part] for term in terms]
        for number in range(self.count):
            words = self.words(number)
            hits = []
            clean = [plain(word[4]) for word in words]
            for parts in filter(None, wanted):
                hits += [range(n, n + len(parts)) for n in range(len(words) - len(parts) + 1) if clean[n:n + len(parts)] == parts]
            lines = {}
            for n, word in enumerate(words):
                lines.setdefault(word[5], []).append(n)
            for members in lines.values():
                text, starts = "", []
                for n in members:
                    starts.append(len(text))
                    text += words[n][4] + " "
                for name in kinds:
                    for match in PATTERNS[name].finditer(text):
                        hits.append([n for n, start in zip(members, starts) if start < match.end() and start + len(words[n][4]) > match.start()])
            for hit in hits:
                rows = {}
                for n in hit:
                    rows.setdefault(words[n][5], []).append(words[n])
                for row in rows.values():
                    box = [min(w[0] for w in row), min(w[1] for w in row), max(w[2] for w in row), max(w[3] for w in row)]
                    spot = {"page": number, "box": [round(value, 5) for value in box], "text": " ".join(w[4] for w in row)}
                    if spot not in spots:
                        spots.append(spot)
        return spots


def paw(box):
    """Los óvalos de una patita dentro del parche, si cabe."""
    wide, high = box[2] - box[0], box[3] - box[1]
    size = min(high * .34, wide * .3)
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return [(x + (dx - rx) * size, y + (dy - ry) * size, x + (dx + rx) * size, y + (dy + ry) * size) for dx, dy, rx, ry in TOES]


def cover(source, target, spots, step=lambda done, total: None):
    """Guarda una copia sin lo marcado. Devuelve False si algo siguiera ahí."""
    source, target = Path(source), Path(target)
    if source.suffix.lower() != ".pdf":
        with Image.open(source) as image:
            image = opaque(ImageOps.exif_transpose(image))  # imagen nueva: sin ubicación ni datos de la cámara
        pen = ImageDraw.Draw(image)
        for spot in spots:
            box = [spot["box"][0] * image.width, spot["box"][1] * image.height, spot["box"][2] * image.width, spot["box"][3] * image.height]
            pen.rectangle(box, fill=DARK)
            for oval in paw(box):
                pen.ellipse(oval, fill=PAW)
        clean = Image.new("RGB", image.size)
        clean.paste(image)
        clean.save(target, **({"quality": 94} if target.suffix.lower() != ".png" else {}))
        return True
    color, light = [value / 255 for value in DARK], [value / 255 for value in PAW]
    hidden = [plain(spot["text"]) for spot in spots if len(plain(spot.get("text") or "")) > 2]
    with pymupdf.open(source) as pdf:
        for number, page in enumerate(pdf):
            boxes = []
            for spot in spots:
                if spot["page"] == number:
                    x0, y0, x1, y1 = spot["box"]
                    shown = pymupdf.Rect(x0 * page.rect.width, y0 * page.rect.height, x1 * page.rect.width, y1 * page.rect.height)
                    boxes.append((shown * page.derotation_matrix).normalize())
            if boxes:
                for link in page.get_links():
                    if any(pymupdf.Rect(link["from"]).intersects(box) for box in boxes):
                        page.delete_link(link)
                for note in list(page.annots() or ()):
                    if any(note.rect.intersects(box) for box in boxes):
                        page.delete_annot(note)
                for field in list(page.widgets() or ()):
                    if any(field.rect.intersects(box) for box in boxes):
                        page.delete_widget(field)
                for box in boxes:
                    # Un poco más bajo que el renglón, para no llevarse los de arriba y abajo.
                    page.add_redact_annot(box + (0, box.height * .16, 0, -box.height * .16), fill=False)
                page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
                shape = page.new_shape()
                for box in boxes:
                    shape.draw_rect(box)
                shape.finish(color=None, fill=color)
                for box in boxes:
                    for oval in paw(box):
                        shape.draw_oval(pymupdf.Rect(oval))
                shape.finish(color=None, fill=light)
                shape.commit()
            step(number + 1, len(pdf) + 1)
        outline = pdf.get_toc()
        if any(word in plain(item[1]) for item in outline for word in hidden):
            pdf.set_toc([])
        pdf.set_metadata({})
        pdf.del_xml_metadata()
        for name in pdf.embfile_names():
            pdf.embfile_del(name)
        pdf.save(target, garbage=4, deflate=True, use_objstms=1)
    with pymupdf.open(target) as pdf:
        for spot in spots:
            page, (x0, y0, x1, y1) = pdf[spot["page"]], spot["box"]
            for word in page.get_text("words"):
                box = pymupdf.Rect(word[:4]) * page.rotation_matrix
                if x0 < (box.x0 + box.x1) / 2 / page.rect.width < x1 and y0 < (box.y0 + box.y1) / 2 / page.rect.height < y1:
                    return False
    return True
