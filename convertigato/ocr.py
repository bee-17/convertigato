"""Leer fotos y escaneados con el lector de texto que ya trae Windows. Nada sale de la PC."""
import asyncio
import statistics
from collections import namedtuple
from pathlib import Path

import pymupdf
from PIL import Image, ImageOps

Word = namedtuple("Word", "x0 y0 x1 y1 text line")  # en píxeles de la imagen que se leyó
FONTS = Path("C:/Windows/Fonts")
LONGEST = 3200
COMMON = set("de la el que en los las un una con por para del se es al como su the of and to in is for with on this that".split())


class Unavailable(Exception):
    """Windows no tiene instalado el lector para ningún idioma."""


def engine(lang="es"):
    from winrt.windows.media.ocr import OcrEngine
    found = [language for language in OcrEngine.available_recognizer_languages if language.language_tag.lower().startswith(lang)]
    reader = OcrEngine.try_create_from_language(found[0]) if found else OcrEngine.try_create_from_user_profile_languages()
    if reader is None:
        raise Unavailable
    return reader


def recognize(image, lang):
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.storage.streams import DataWriter

    async def work():
        writer = DataWriter()
        writer.write_bytes(image.tobytes())
        bitmap = SoftwareBitmap(BitmapPixelFormat.GRAY8, image.width, image.height)
        bitmap.copy_from_buffer(writer.detach_buffer())
        return await engine(lang).recognize_async(bitmap)
    result = asyncio.run(work())
    words = []
    for number, line in enumerate(result.lines):
        for word in line.words:
            box = word.bounding_rect
            words.append(Word(box.x, box.y, box.x + box.width, box.y + box.height, word.text, number))
    return words, result.text_angle or 0


def upright(image, lang):
    """Lee la imagen; si está de lado o torcida, la endereza primero. Devuelve (imagen derecha, palabras)."""
    image = ImageOps.autocontrast(image.convert("L"), cutoff=1)
    if max(image.size) > LONGEST:
        image.thumbnail((LONGEST, LONGEST))
    words, angle = recognize(image, lang)
    if sense(words)[0] < len(words) * .12:  # casi no salen palabras comunes: quizá la hoja está echada o de cabeza
        tries = [(image, words, angle)] + [(turned, *recognize(turned, lang)) for turned in (image.rotate(turn, expand=True) for turn in (90, 180, 270))]
        image, words, angle = max(tries, key=lambda found: sense(found[1]))
    if .4 < abs(angle) < 20:
        image = image.rotate(angle, expand=True, fillcolor=255, resample=Image.BICUBIC)
        words, _ = recognize(image, lang)
    return image, words


def sense(words):
    """Qué tanto parece texto de verdad: (palabras comunes, letras en palabras largas)."""
    return sum(word.text.lower() in COMMON for word in words), sum(len(word.text) for word in words if len(word.text) > 3 and word.text.isalpha())


def as_text(words):
    lines = {}
    for word in words:
        lines.setdefault(word.line, []).append(word.text)
    return "\n".join(" ".join(line) for line in lines.values())


def is_picture(image, words):
    """Un dibujo, foto o pantalla donde el texto es lo de menos: ahí hay que conservar la imagen."""
    small = image.convert("RGB")
    small.thumbnail((240, 240))
    total = small.width * small.height
    ink = sum(ImageOps.autocontrast(small.convert("L"), cutoff=1).histogram()[:200]) / total
    tones = small.convert("HSV").getchannel("S").histogram()
    pale, color = sum(tones[30:]) / total, sum(tones[70:]) / total
    side = min(1, LONGEST / max(image.size))  # las palabras se midieron en la copia que se leyó
    cover = sum((word.x1 - word.x0) * (word.y1 - word.y0) for word in words) / (image.width * image.height * side * side)
    return not words or len(words) < 25 and (ink > .35 or pale > .25) or cover < .12 and color > .35


def page_image(page, dpi=200):
    picture = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    return Image.frombytes("L", (picture.width, picture.height), picture.samples)


def is_scan(page):
    """Una página sin texto, con una imagen que la cubre casi toda."""
    if len(page.get_text().strip()) >= 15:
        return False
    whole = abs(page.rect)
    return any(abs(pymupdf.Rect(info["bbox"]) & page.rect) > .45 * whole for info in page.get_image_info())


def foot(word):
    """La línea sobre la que se apoya la palabra, sin contar las letras que bajan (g, p, y)."""
    tall = any(c.isupper() or c.isdigit() or c in "bdfhklt" for c in word.text)
    low = .22 if any(c in "gjpqy()¿¡Q" for c in word.text) else .1 if any(c in ",;" for c in word.text) else .01
    return word.y1 - (word.y1 - word.y0) * low / ((.73 if tall else .54) + low)


def straighten(words):
    """Corrige la inclinación que le quede a la hoja, según cómo suben o bajan los renglones largos."""
    lines = {}
    for word in words:
        lines.setdefault(word.line, []).append(word)
    slopes = []
    for line in lines.values():
        far = (line[-1].x0 - line[0].x0)
        if len(line) > 3 and far > 0:
            half = len(line) // 2
            middle = lambda part: (statistics.mean(word.x0 for word in part), statistics.median(map(foot, part)))
            (x0, y0), (x1, y1) = middle(line[:half]), middle(line[half:])
            slopes += [(y1 - y0) / (x1 - x0)] * len(line)
    slope = statistics.median(slopes) if slopes else 0
    if not .0008 < abs(slope) < .1:
        return words
    return [Word(w.x0 + slope * w.y1, w.y0 - slope * w.x0, w.x1 + slope * w.y1, w.y1 - slope * w.x0, w.text, w.line) for w in words]


def rows(lines):
    """La línea base de cada renglón; los que están a la misma altura (texto y número de página) comparten una."""
    bases = {key: statistics.median(map(foot, line)) for key, line in lines.items()}
    order = sorted(bases, key=bases.get)
    for before, key in zip(order, order[1:]):
        high = statistics.median(word.y1 - word.y0 for word in lines[key])
        if bases[key] - bases[before] < high * .35:
            bases[key] = bases[before]
    return bases


def typeface(words):
    """Qué letra es: con la correcta, todas las palabras dan el mismo tamaño. Devuelve (archivo, tamaño por palabra)."""
    best = None
    for name in ("arial", "times", "calibri", "cour"):
        file = FONTS / f"{name}.ttf"
        if not file.exists():
            continue
        font = pymupdf.Font(fontfile=str(file))
        sizes = [(word.x1 - word.x0) / max(.05, font.text_length(word.text, 1) - .06) for word in words]
        solid = [size for word, size in zip(words, sizes) if len(word.text) > 3] or sizes
        middle = statistics.median(solid)
        spread = statistics.median(abs(size / middle - 1) for size in solid)
        if best is None or spread < best[0]:
            best = spread, name, file, sizes
    return best[1:]


def write_page(pdf, at, image, words, width):
    """Una página nueva con el texto leído, cada palabra donde estaba, para que el motor la arme como a cualquier otra."""
    scale = width / image.width
    page = pdf.new_page(at, width=width, height=image.height * scale)
    lines = {}
    for word in straighten(words):
        lines.setdefault(word.line, []).append(Word(*(value * scale for value in word[:4]), word.text, word.line))
    if not lines:
        return
    every = [word for line in lines.values() for word in line]
    name, file, sizes = typeface(every)
    size_by = dict(zip(map(id, every), sizes))
    body = statistics.median(size_by[id(word)] for word in every for _ in word.text)
    page.insert_font(fontname=name, fontfile=str(file))
    bases = rows(lines)
    for key, line in lines.items():
        size = statistics.median(size_by[id(word)] for word in line for _ in word.text)
        if size < body * .6:  # letritas de un logo o un sello: se leen mal y solo ensucian
            continue
        # Las negritas salen un poco más anchas: solo cuenta como título si la diferencia es clara.
        size = round(body * 2) / 2 if -.2 < size / body - 1 < .18 or len(line[0].text) < 3 and len(line) == 1 else round(size)
        for word in line:
            page.insert_text((word.x0, bases[key]), word.text + " ", fontname=name, fontsize=max(5, size))


def readable(source, target, lang="es", step=lambda done, total: None):
    """Copia el PDF (o la foto) cambiando lo escaneado por texto. Devuelve los números de página que leyó."""
    read = []
    if Path(source).suffix.lower() != ".pdf":
        with Image.open(source) as photo, pymupdf.open() as pdf:
            image, words = upright(ImageOps.exif_transpose(photo), lang)
            if not words:
                return []
            write_page(pdf, -1, image, words, 595 if image.height >= image.width else 842)
            pdf.save(target)
        return [1]
    with pymupdf.open(source) as pdf:
        for number in range(len(pdf)):
            if is_scan(pdf[number]):
                image, words = upright(page_image(pdf[number]), lang)
                if words and not is_picture(image, words):
                    write_page(pdf, number, image, words, pdf[number].rect.width)
                    pdf.delete_page(number + 1)
                    read.append(number + 1)
            step(number + 1, len(pdf))
        if read:
            pdf.save(target, garbage=1)
    return read
