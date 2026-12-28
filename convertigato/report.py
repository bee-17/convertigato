"""La boletita: qué tanto del texto llegó al Word y qué páginas conviene mirar."""
import re
import zipfile
from xml.etree import ElementTree

import pymupdf

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
LINE = re.compile(r"[\W_]+")
GOOD = .97


def letters(text):
    return LINE.sub("", text).lower()


def written(docx):
    """Todo el texto del Word (también encabezados y cuadros), cuántas imágenes y cuántas tablas."""
    text, images, tables = [], 0, 0
    with zipfile.ZipFile(docx) as package:
        for name in package.namelist():
            if re.fullmatch(r"word/(document|header\d*|footer\d*|footnotes)\.xml", name):
                data = package.read(name)
                root = ElementTree.fromstring(data)
                text += [node.text or "" for node in root.iter(W + "t")]
                if "document" in name:
                    images = data.count(b"<a:blip ")
                    tables = sum(1 for _ in root.iter(W + "tbl"))
    return letters("".join(text)), images, tables


def found(line, whole):
    """Cuántas letras del renglón están en el Word."""
    clean = letters(line)
    if clean in whole:
        return len(clean)
    rest = letters(re.sub(r"^\s*\w{1,4}[.)]\s+", "", line))  # el número de una lista lo pone Word
    if rest and rest in whole:
        return len(clean)
    words, hit = [letters(word) for word in line.split()], 0
    for n, word in enumerate(words):
        near = ("".join(words[max(0, n - 1):n + 1]), "".join(words[n:n + 2]))
        hit += len(word) if any(len(part) > len(word) and part in whole for part in near) else 0
    return hit


def compare(pdf_path, docx, read=()):
    """`read`: páginas que se leyeron de una foto."""
    whole, images, tables = written(docx)
    total = kept = words = 0
    review = []
    with pymupdf.open(pdf_path) as pdf:
        for number, page in enumerate(pdf, 1):
            text = page.get_text()
            words += len(text.split())
            lines = [line for line in text.splitlines() if letters(line)]
            size = sum(len(letters(line)) for line in lines)
            hit = sum(found(line, whole) for line in lines)
            if number in read:  # no hay con qué comparar: el original es una foto
                review.append([number, "read"])
                continue
            total, kept = total + size, kept + hit
            if size and hit < size * .25:
                review.append([number, "picture"])
            elif size and hit < size * GOOD:
                review.append([number, "missing"])
    score = None if not total else 100 if kept == total else min(99.9, int(1000 * kept / total) / 10)
    return {"score": score, "words": words, "images": images, "tables": tables, "review": review}
