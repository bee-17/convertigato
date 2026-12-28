"""Lo que sabe hacer Convertigato. Cada tarea recibe archivos y devuelve (resultado, nota)."""
import io
import logging
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

import pi_heif
import pymupdf
from lxml import etree
from PIL import Image, ImageOps, ImageSequence

from . import cutout, marks, motor, ocr, office, pictures, privacy, recipes, report, scan, sheets, signature

pymupdf.TOOLS.mupdf_display_errors(False)
if hasattr(pymupdf, "no_recommend_layout"):
    pymupdf.no_recommend_layout()
pi_heif.register_heif_opener()  # las fotos de iPhone

COMMON = ("jpg", "jpeg", "png", "webp")
IMAGES = COMMON + ("heic", "heif", "avif", "gif", "bmp", "tif", "tiff")
ACCEPTS = {"word": ("pdf",) + IMAGES, "text": ("pdf",) + IMAGES + office.KINDS, "hide": ("pdf",) + COMMON, "img": ("pdf",) + IMAGES + office.KINDS,
           "pdf": IMAGES + office.KINDS, "join": ("pdf",) + IMAGES + office.KINDS, "cut": ("pdf",), "zip": ("pdf",),
           "desk": ("pdf",) + IMAGES, "sign": ("pdf",) + COMMON, "number": ("pdf",) + office.KINDS, "stamp": ("pdf",) + COMMON + office.KINDS, "lock": ("pdf",) + office.KINDS, "bare": IMAGES, "scan": IMAGES, "recipe": ("pdf",) + IMAGES + office.KINDS, "ppt": ("pdf",) + IMAGES, "xls": ("pdf",) + office.WORD}
GROUP = ("pdf", "ppt", "join", "desk", "scan")  # juntan la lista en un solo archivo (las dos primeras, solo las imágenes)
ZIP = {"soft": (200, 82), "medium": (144, 70), "strong": (100, 50)}  # puntos por pulgada, calidad


class Problem(Exception):
    """Algo que la persona puede entender o corregir. El texto está en i18n.js."""


def kind(path):
    return Path(path).suffix[1:].lower()


def open_pdf(path):
    try:
        pdf = pymupdf.open(path)
    except Exception as error:
        raise Problem("missing" if not Path(path).exists() else "bad_file") from error
    if pdf.needs_pass:
        pdf.close()
        raise Problem("password")
    if not len(pdf):
        pdf.close()
        raise Problem("bad_file")
    return pdf


def locked(path):
    """Si es un PDF que pide contraseña para abrirse."""
    if kind(path) != "pdf":
        return False
    try:
        with pymupdf.open(path) as pdf:
            return bool(pdf.needs_pass)
    except Exception:
        return False


def group(name):
    return "office" if name in office.KINDS else "image" if name in IMAGES else name


def pages(path):
    """Cuántas páginas tiene; None si es imagen o no se puede leer."""
    if kind(path) != "pdf":
        return None
    try:
        with open_pdf(path) as pdf:
            return len(pdf)
    except Problem:
        return None


def free_path(folder, name):
    """Agrega (2), (3)... en vez de pisar un archivo que ya existe."""
    first = Path(folder) / name
    path, number = first, 2
    while path.exists():
        path = first.with_name(f"{first.stem} ({number}){first.suffix}")
        number += 1
    return path


def parse_pages(text, total):
    """'1-3, 5' -> [(1, 3), (5, 5)]. Vacío: una por una."""
    text = (text or "").strip()
    if not text:
        return [(n, n) for n in range(1, total + 1)]
    groups = []
    for part in re.split(r"[,;]", text):
        match = re.fullmatch(r"\s*(\d+)\s*(?:[-–a]\s*(\d+)\s*)?", part)
        if not match:
            raise Problem("bad_pages")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= total:
            raise Problem("no_pages")
        groups.append((first, last))
    return groups


def to_word(sources, out, options, step):
    source, result = sources[0], out / f"{sources[0].stem}.docx"
    photo = kind(source) != "pdf"
    if photo:
        image = open_image(source)
        try:
            _, words = ocr.upright(image, options.get("lang", "es"))
        except ocr.Unavailable:  # sin lector, al menos queda la imagen
            words = []
        if ocr.is_picture(image, words):
            pictures.to_word([(image, ocr.as_text(words))], result)
            return "picture"
        scans, slides = 1, False
    else:
        with open_pdf(source) as pdf:
            scans = sum(ocr.is_scan(page) for page in pdf)
            slides = sum(page.rect.width > page.rect.height * 1.2 for page in pdf) > len(pdf) / 2
    share = .5 if scans else 0  # leer fotos es la primera mitad del camino
    with tempfile.TemporaryDirectory() as temporary:
        ready, read = source, []
        if scans:
            copy = Path(temporary) / "leido.pdf"
            try:
                read = ocr.readable(source, copy, options.get("lang", "es"), lambda done, total: step(done * share, total))
            except ocr.Unavailable as error:
                raise Problem("no_reader") from error
            if read:
                ready = copy
        try:
            motor.convierte(str(ready), str(result), lambda done, total: step(total * share + done * (1 - share), total))
        except ValueError as error:
            if str(error) != "empty":
                raise
            with open_pdf(source) as pdf:  # puras imágenes, sin nada que leer
                if not any(page.get_image_info() for page in pdf):
                    raise Problem("no_text") from error
                shots = [page.get_pixmap(dpi=150) for page in pdf]
            pictures.to_word([(Image.frombytes("RGB", (shot.width, shot.height), shot.samples), "") for shot in shots], result)
            return "picture"
        try:
            grade = report.compare(ready, result, read)
        except Exception:  # la boletita es un extra: el Word ya está hecho
            logging.exception("No se pudo revisar el resultado")
            grade = None
    return "read" if read else "slides" if slides else None, grade


def to_text(sources, out, options, step):
    source, parts, read = sources[0], [], False
    lang = options.get("lang", "es")

    def look(image):
        return ocr.as_text(ocr.upright(image, lang)[1])
    try:
        if kind(source) != "pdf":
            parts, read = [look(open_image(source))], True
        else:
            with open_pdf(source) as pdf:
                for number, page in enumerate(pdf, 1):
                    scan = ocr.is_scan(page)
                    parts.append(look(ocr.page_image(page)) if scan else page.get_text(sort=True).strip())
                    read = read or scan
                    step(number, len(pdf))
    except ocr.Unavailable as error:
        raise Problem("no_reader") from error
    if not any(part.strip() for part in parts):
        raise Problem("no_text")
    (out / f"{source.stem}.txt").write_text("\n\n".join(parts) + "\n", "utf-8")
    return "read" if read else None


def hide(sources, out, options, step):
    source, spots = sources[0], options.get("spots")
    if not spots:
        raise Problem("no_spots")
    word = "sin datos" if options.get("lang", "es") == "es" else "clean"
    if kind(source) == "pdf":
        open_pdf(source).close()
    if not privacy.cover(source, out / f"{source.stem} - {word}{source.suffix.lower()}", spots, step):
        raise Problem("hide_failed")
    return None


def save_image(image, path):
    if path.suffix in (".jpg", ".jpeg"):
        if image.mode in ("RGBA", "LA", "P"):
            image = image.convert("RGBA")
            white = Image.new("RGB", image.size, "white")
            white.paste(image, mask=image.getchannel("A"))
            image = white
        image.convert("RGB").save(path, quality=92, optimize=True)
    elif path.suffix == ".webp":
        image.save(path, quality=90)
    else:
        image.save(path)


def open_image(path):
    try:
        image = Image.open(path)
        image.load()
        return ImageOps.exif_transpose(image)
    except FileNotFoundError as error:
        raise Problem("missing") from error
    except Exception as error:
        raise Problem("bad_file") from error


def to_images(sources, out, options, step):
    source, fmt = sources[0], options.get("image", "png")
    if kind(source) != "pdf":
        save_image(open_image(source), out / f"{source.stem}.{fmt}")
        return None
    with open_pdf(source) as pdf:
        total, digits = len(pdf), len(str(len(pdf)))
        folder = out
        if total > 1:
            folder = out / f"{source.stem} - {'imágenes' if options.get('lang', 'es') == 'es' else 'images'}"
            folder.mkdir()
        for number, page in enumerate(pdf, 1):
            picture = page.get_pixmap(dpi=options.get("dpi", 150))
            name = f"{source.stem}.{fmt}" if total == 1 else f"{number:0{digits}}.{fmt}"
            save_image(Image.frombytes("RGB", (picture.width, picture.height), picture.samples), folder / name)
            step(number, total)
    return None


def add_image(pdf, path):
    """Una página del ancho de una A4 y del alto que pida la imagen."""
    if kind(path) in ("tif", "tiff"):  # puede traer varias hojas
        open_image(path).close()
        with Image.open(path) as sheets_inside:
            images = [frame.convert("RGB") for frame in ImageSequence.Iterator(sheets_inside)]
    else:
        images = [open_image(path)]
    for image in images:
        put_image(pdf, path, image)


def put_image(pdf, path, image):
    page = pdf.new_page(width=595, height=max(40, 595 * image.height / image.width))
    with Image.open(path) as original:
        turned = original.getexif().get(274, 1) != 1
    if kind(path) not in ("jpg", "jpeg", "png") or turned:
        buffer = io.BytesIO()
        if "A" in image.mode or "transparency" in image.info:
            image = image.convert("RGBA")
            image.save(buffer, "PNG")
        else:
            image.convert("RGB").save(buffer, "JPEG", quality=94)
        page.insert_image(page.rect, stream=buffer.getvalue())
    else:
        page.insert_image(page.rect, filename=str(path))


def as_pdf(source, folder, step=lambda share: None):
    """El mismo archivo en PDF, si es de Office."""
    if kind(source) not in office.KINDS:
        return source
    folder = Path(folder)
    folder.mkdir(exist_ok=True)
    try:
        return office.to_pdf(source, folder / f"{source.stem}.pdf", step)
    except office.Missing as error:
        raise Problem("no_office") from error
    except office.Locked as error:
        raise Problem("password") from error
    except (office.Failed, zipfile.BadZipFile, etree.XMLSyntaxError) as error:
        raise Problem("bad_file") from error


def to_pdf(sources, out, options, step):
    if kind(sources[0]) not in office.KINDS:
        return join(sources, out, options, step)
    made = as_pdf(sources[0], out, lambda share: step(share, 1))
    try:
        fonts = office.missing_fonts(sources[0])
    except (OSError, zipfile.BadZipFile):
        fonts = []
    return None, {"pages": pages(made), "fonts": fonts}


def join(sources, out, options, step):
    with pymupdf.open() as result:
        for number, source in enumerate(sources, 1):
            if kind(source) == "pdf":
                with open_pdf(source) as pdf:
                    result.insert_pdf(pdf)
            else:
                add_image(result, source)
            step(number, len(sources) + 1)
        word = "unido" if options.get("lang", "es") == "es" else "joined"
        name = sources[0].stem if len(sources) == 1 else f"{sources[0].stem} - {word}"
        result.save(out / f"{name}.pdf", garbage=4, deflate=True, use_objstms=1)
    return None


def cut(sources, out, options, step):
    source = sources[0]
    with open_pdf(source) as pdf:
        groups = parse_pages(options.get("pages"), len(pdf))
        folder, word = out, "página" if options.get("lang", "es") == "es" else "page"
        if len(groups) > 1:
            folder = out / f"{source.stem} - {'dividido' if word == 'página' else 'split'}"
            folder.mkdir()
        digits = len(str(len(pdf)))
        for number, (first, last) in enumerate(groups, 1):
            with pymupdf.open() as piece:
                piece.insert_pdf(pdf, from_page=first - 1, to_page=last - 1)
                span = f"{word} {first:0{digits}}" if first == last else f"{word}s {first:0{digits}}-{last:0{digits}}"
                piece.save(free_path(folder, f"{source.stem} - {span}.pdf"), garbage=4, deflate=True, use_objstms=1)
            step(number, len(groups))
    return None


def shrink(sources, out, options, step):
    source = sources[0]
    dpi, quality = ZIP[options.get("zip", "medium")]
    target = out / f"{source.stem} - {'liviano' if options.get('lang', 'es') == 'es' else 'light'}.pdf"
    with open_pdf(source) as pdf:
        step(1, 5)
        pdf.rewrite_images(dpi_threshold=int(dpi * 1.15), dpi_target=dpi, quality=quality, lossy=True, lossless=True)
        step(3, 5)
        pdf.save(target, garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, use_objstms=1)
    if target.stat().st_size >= source.stat().st_size * .97:
        shutil.copy(source, target)
        return "already_light"
    return None, {"before": source.stat().st_size}


def to_ppt(sources, out, options, step):
    source = sources[0]
    if kind(source) == "pdf":
        with open_pdf(source) as pdf:
            shape, total, shots = (pdf[0].rect.width, pdf[0].rect.height), len(pdf) * 1.3, []
            for number, page in enumerate(pdf, 1):
                shot = page.get_pixmap(dpi=min(200, int(1920 * 72 / max(page.rect.width, page.rect.height))))
                shots.append(Image.frombytes("RGB", (shot.width, shot.height), shot.samples))
                step(number, total)
        pictures.to_slides(shots, out / f"{source.stem}.pptx", shape)
        return "as_pictures"
    shots = []
    for number, path in enumerate(sources, 1):
        image = open_image(path)
        image.thumbnail((2560, 2560))
        shots.append(image)
        step(number, len(sources) * 1.3)
    pictures.to_slides(shots, out / f"{source.stem}.pptx")
    return None


def to_xls(sources, out, options, step):
    source = sources[0]
    with open_pdf(source) as pdf:
        found = sheets.tables(pdf, step)
    if not found:
        raise Problem("no_tables")
    sheets.write(found, out / f"{source.stem}.xlsx", ("Tabla", "pág.") if options.get("lang", "es") == "es" else ("Table", "p."))
    return None, {"sheets": len(found)}


def desk(sources, out, options, step):
    """`order`: [(archivo, página, giro)] como quedó en la mesa."""
    order = [(Path(path), page, turn) for path, page, turn in options.get("order") or ()]
    if not order:
        raise Problem("no_order")
    word = "ordenado" if options.get("lang", "es") == "es" else "arranged"
    target = out / f"{sources[0].stem} - {word}.pdf"
    numbers = [page for _, page, _ in order]
    if len({path for path, *_ in order}) == 1 and kind(order[0][0]) == "pdf" and len(set(numbers)) == len(numbers):
        with open_pdf(order[0][0]) as pdf:  # así conserva los enlaces y el índice
            pdf.select(numbers)
            for page, (_, _, turn) in zip(pdf, order):
                page.set_rotation((page.rotation + turn) % 360)
            step(1, 2)
            pdf.save(target, garbage=4, deflate=True, use_objstms=1)
        return None
    opened = {}
    try:
        with pymupdf.open() as result:
            for number, (path, page, turn) in enumerate(order, 1):
                if kind(path) == "pdf":
                    if path not in opened:
                        opened[path] = open_pdf(path)
                    result.insert_pdf(opened[path], from_page=page, to_page=page, final=False)
                else:
                    put_image(result, path, open_image(path))
                last = result[-1]
                last.set_rotation((last.rotation + turn) % 360)
                step(number, len(order) + 1)
            result.save(target, garbage=4, deflate=True, use_objstms=1)
    finally:
        for pdf in opened.values():
            pdf.close()
    return None


def sign(sources, out, options, step):
    source, marks, png = sources[0], options.get("marks"), options.get("signature")
    if not marks or not png:
        raise Problem("no_marks")
    target = out / f"{source.stem} - {'firmado' if options.get('lang', 'es') == 'es' else 'signed'}{source.suffix.lower()}"
    if kind(source) != "pdf":
        save_image(signature.on_image(open_image(source), png, marks), target)
        return None
    with open_pdf(source) as pdf:
        certified = pdf.get_sigflags() > 0
        signature.on_pdf(pdf, png, marks)
        step(1, 2)
        pdf.save(target, garbage=4, deflate=True, use_objstms=1)
    return "was_signed" if certified else None


def number_pages(pdf, options, only=None, total=None):
    """Escribe los números. `only`: numera una sola hoja, como si fuera esa del total. Devuelve en cuántas ya había algo."""
    total = total or len(pdf)
    skip, taken = int(options.get("cover") == "skip" and total > 1), 0
    for place in range(skip, total) if only is None else [only]:
        text = str(place + 1 - skip)
        if options.get("count") == "of":
            text += f" {'de' if options.get('lang', 'es') == 'es' else 'of'} {total - skip}"
        taken += marks.number(pdf[place if only is None else 0], text, options.get("place", "bottom"))
    return taken


def number(sources, out, options, step):
    source = sources[0]
    with open_pdf(source) as pdf:
        signed = pdf.get_sigflags() > 0
        taken, total = number_pages(pdf, options), len(pdf)
        step(1, 2)
        pdf.save(out / f"{source.stem} - {'numerado' if options.get('lang', 'es') == 'es' else 'numbered'}.pdf", garbage=4, deflate=True, use_objstms=1)
    return "was_signed" if signed else "on_top" if taken > total / 3 else None


def stamp(sources, out, options, step):
    source, text = sources[0], (options.get("text") or "").strip()[:60]
    if not text:
        raise Problem("no_stamp")
    how = text, options.get("look", "diagonal"), options.get("strength", "soft")
    target = out / f"{source.stem} - {'con marca' if options.get('lang', 'es') == 'es' else 'watermarked'}{source.suffix.lower()}"
    if kind(source) != "pdf":
        save_image(marks.on_image(open_image(source), *how), target)
        return None
    with open_pdf(source) as pdf:
        signed, used = pdf.get_sigflags() > 0, {}
        for place, page in enumerate(pdf, 1):
            marks.on_page(page, *how, used)
            step(place, len(pdf) + 1)
        pdf.save(target, garbage=4, deflate=True, use_objstms=1)
    return "was_signed" if signed else None


def lock(sources, out, options, step):
    """Pone la contraseña o, con `take`, la quita (hay que saberla)."""
    source, key, spanish = sources[0], options.get("key") or "", options.get("lang", "es") == "es"
    if not key:
        raise Problem("no_key")
    if not options.get("take"):
        with open_pdf(source) as pdf:
            signed = pdf.get_sigflags() > 0
            pdf.save(out / f"{source.stem} - {'con contraseña' if spanish else 'protected'}.pdf", garbage=4, deflate=True, use_objstms=1,
                     encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=key, owner_pw=key)
        return "was_signed" if signed else None
    if not locked(source):
        open_pdf(source).close()
        raise Problem("not_locked")
    with pymupdf.open(source) as pdf:
        if not pdf.authenticate(key):
            raise Problem("wrong_key")
        name = re.sub(r" - (con contraseña|protected)( \(\d+\))?$", "", source.stem)
        pdf.save(out / f"{name} - {'sin contraseña' if spanish else 'unlocked'}.pdf", garbage=4, deflate=True, use_objstms=1, encryption=pymupdf.PDF_ENCRYPT_NONE)
    return None


def bare(sources, out, options, step):
    """Sin fondo. `mask`: el recorte ya revisado; si no viene, lo calcula."""
    source = sources[0]
    image = open_image(source)
    step(1, 4)
    if options.get("mask"):
        with Image.open(io.BytesIO(options["mask"])) as given:
            alpha = given.convert("L").resize(image.size, Image.LANCZOS)
    else:
        try:
            alpha = cutout.mask(image)
        except cutout.Missing as error:
            raise Problem("no_model") from error
    if alpha.getextrema()[1] < 60:
        raise Problem("no_object")
    step(3, 4)
    made = cutout.compose(image, alpha, options.get("back"), options.get("frame"), options.get("shade"))
    name = f"{source.stem} - {'sin fondo' if options.get('lang', 'es') == 'es' else 'no background'}"
    save_image(made, out / f"{name}.{'png' if made.mode == 'RGBA' else 'jpg'}")
    return None


def scanned(sources, out, options, step):
    """Fotos de hojas a un PDF. `sheets`: lo elegido para cada una; si no viene, busca la hoja sola."""
    chosen = options.get("sheets") or [{} for _ in sources]
    with pymupdf.open() as pdf:
        for place, (source, sheet) in enumerate(zip(sources, chosen), 1):
            image = open_image(source)
            flat = scan.flatten(image, sheet.get("corners") or scan.corners(image), sheet.get("look") or options.get("scan", "color"), sheet.get("turn", 0))
            shape = flat.height / flat.width
            size = (595, 842) if abs(shape - 297 / 210) < .02 else (842, 595) if abs(shape - 210 / 297) < .02 else (595, 595 * shape)
            buffer = io.BytesIO()
            flat.save(buffer, "JPEG", quality=86, optimize=True)
            pdf.new_page(width=size[0], height=size[1]).insert_image((0, 0, *size), stream=buffer.getvalue(), keep_proportion=False)
            step(place, len(sources) + 1)
        count = len(pdf)
        pdf.save(out / f"{sources[0].stem} - {'escaneado' if options.get('lang', 'es') == 'es' else 'scanned'}.pdf", garbage=4, deflate=True, use_objstms=1)
    return None, {"pages": count, "fonts": []}


def recipe(sources, out, options, step):
    """Hace todos los pasos seguidos y entrega solo el último resultado."""
    what, stage = options["recipe"], options.get("stage", lambda name: None)
    todo, notes = recipes.steps(what), []
    total = len(todo) + 1
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as kitchen:
        current = sources[0]
        if len(sources) > 1 or kind(current) != "pdf":
            stage("join" if len(sources) > 1 else "pdf")
            (Path(kitchen) / "0").mkdir()
            join(sources, Path(kitchen) / "0", options, lambda done, all_of: step(done / all_of, total))
            current = next((Path(kitchen) / "0").iterdir())
        else:
            open_pdf(current).close()
        for place, name in enumerate(todo, 1):
            stage(name)
            step(place, total)
            folder = Path(kitchen) / str(place)
            folder.mkdir()
            details = what[name] if isinstance(what[name], dict) else {name: what[name]}
            note = RUN[name]([current], folder, {**options, **details, "take": False}, lambda done, all_of: step(place + done / all_of, total))
            notes.append(note[0] if isinstance(note, tuple) else note)
            current = next(folder.iterdir())
        name = recipes.file_name(options.get("name") or "") or recipes.file_name(f"{sources[0].stem} - {what['name']}")
        shutil.copy(current, out / f"{name}.pdf")
    return next((note for note in notes if note in ("was_signed", "on_top")), None), {"pages": None if what["lock"] else pages(out / f"{name}.pdf"), "fonts": []}


def sample(task, path, options, width=360):
    """Cómo quedará una hoja: (imagen, si es la hoja de verdad). Sin archivo, o si es de Office, usa una en blanco."""
    cooking = options.get("recipe") if task == "recipe" else None
    numbers = cooking["number"] if cooking else options if task == "number" else None
    if cooking:
        options = {**options, "text": "", **(cooking["stamp"] or {}), "cover": (numbers or {}).get("cover")}
    how = (options.get("text") or "").strip()[:60], options.get("look", "diagonal"), options.get("strength", "soft")
    if path and kind(path) in IMAGES and not numbers:
        image = open_image(path)
        image.thumbnail((width, width * 2))
        return (marks.on_image(image, *how) if how[0] else image), True
    real, total = bool(path) and kind(path) == "pdf", 9
    with pymupdf.open() as one:
        if real:
            with open_pdf(path) as pdf:
                total = len(pdf)
                place = int(bool(numbers) and options.get("cover") == "skip" and total > 1)
                one.insert_pdf(pdf, from_page=place, to_page=place, links=False, annots=True)
        else:
            place = int(options.get("cover") == "skip")
            one.new_page()
        if numbers:
            number_pages(one, {**options, **numbers}, only=place, total=total)
        if task != "number" and how[0]:
            marks.on_page(one[0], *how, {})
        shot = one[0].get_pixmap(matrix=pymupdf.Matrix(width / one[0].rect.width, width / one[0].rect.width))
        return Image.frombytes("RGB", (shot.width, shot.height), shot.samples), real


RUN = {"bare": bare, "scan": scanned, "recipe": recipe, "number": number, "stamp": stamp, "lock": lock, "desk": desk, "sign": sign, "ppt": to_ppt, "xls": to_xls, "word": to_word, "text": to_text, "hide": hide, "img": to_images, "pdf": to_pdf, "join": join, "cut": cut, "zip": shrink}


def run(task, sources, folder, options, step=lambda done, total: None):
    """Trabaja en una carpeta aparte y solo entrega lo que terminó bien."""
    sources = [Path(source) for source in sources]
    for source in sources:
        if not source.is_file():
            raise Problem("missing")
    Path(folder).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".convertigato-", dir=folder) as temporary, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as aside:
        documents = [source for source in sources if kind(source) in office.KINDS]
        if documents and task != "pdf":  # lo de Office pasa primero por PDF
            total, share, inner = len(documents), .7, step
            options.get("stage", lambda name: None)("pdf")
            for number, source in enumerate(documents):
                made = as_pdf(source, Path(aside) / str(number), lambda part: inner((number + part) * share, total))
                sources[sources.index(source)] = made
            step = lambda done, all_of: inner(share + (1 - share) * done / all_of, 1)
        note = RUN[task](sources, Path(temporary), options, step)
        note, grade = note if isinstance(note, tuple) else (note, None)
        made = next(Path(temporary).iterdir())
        target = free_path(folder, made.name)
        shutil.move(made, target)
    return target, note, grade


def size(path):
    path = Path(path)
    return sum(file.stat().st_size for file in path.rglob("*") if file.is_file()) if path.is_dir() else path.stat().st_size
