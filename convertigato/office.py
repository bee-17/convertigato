"""Word, PowerPoint y Excel a PDF, con una copia recortada de LibreOffice que trabaja escondida y sin internet."""
import csv
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import winreg
import zipfile
from pathlib import Path

from lxml import etree

from .settings import DATA

WORD, SLIDES, SHEETS = ("docx", "doc", "odt", "rtf"), ("pptx", "ppt", "odp"), ("xlsx", "xls", "ods", "csv")
KINDS = WORD + SLIDES + SHEETS
LIMIT = 600  # segundos
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
AFTER_SETUP = ("headerFooter", "rowBreaks", "colBreaks", "customProperties", "cellWatches", "ignoredErrors", "smartTags", "drawing", "legacyDrawing",
               "legacyDrawingHF", "drawingHF", "picture", "oleObjects", "controls", "webPublishItems", "tableParts", "extLst")
SAFE = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="BlockUntrustedRefererLinks" oor:op="fuse"><value>true</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="FirstRun" oor:op="fuse"><value>false</value></prop></item>
</oor:items>"""


class Missing(Exception):
    """No está el paquete de Office."""


class Locked(Exception):
    """El archivo tiene contraseña."""


class Failed(Exception):
    pass


def program():
    places = [os.environ.get("CONVERTIGATO_OFFICE"), Path(sys.executable).parent / "office", DATA / "office", Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "LibreOffice"]
    for place in filter(None, places):
        file = Path(place) / "program" / "soffice.com"
        if file.is_file():
            return file
    raise Missing


def call(source, kind, folder, step, extra=()):
    """Una conversión. `step` avisa cada poco y puede cancelar."""
    profile = DATA / "office-perfil"
    settings = profile / "user" / "registrymodifications.xcu"
    if not settings.exists():  # sin macros y sin traer nada de afuera
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text(SAFE, "utf-8")
    order = [str(program()), f"-env:UserInstallation={profile.as_uri()}", "--headless", "--norestore", "--nolockcheck", *extra,
             "--convert-to", kind, "--outdir", str(folder), str(source)]
    process = subprocess.Popen(order, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    began = time.monotonic()
    try:
        while process.poll() is None:
            spent = time.monotonic() - began
            if spent > LIMIT:
                raise Failed("tardó demasiado")
            step(1 - math.exp(-spent / 7))  # no dice cuánto falta: avanza cada vez más despacio
            time.sleep(.1)
    finally:
        if process.poll() is None:  # soffice.com abre otro proceso: se cierran los dos
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            process.wait(10)
    result = Path(folder) / f"{Path(source).stem}.{kind}"
    if not result.exists():
        raise Failed("no salió el archivo")
    return result


def is_locked(path):
    """Un .docx con contraseña ya no es un zip por dentro."""
    with open(path, "rb") as file:
        return file.read(4) == b"\xd0\xcf\x11\xe0" and Path(path).suffix.lower() in (".docx", ".pptx", ".xlsx")


# --- Excel: que nada quede cortado ---
def csv_filter(path):
    """Con qué se separan las columnas y cómo están guardadas las tildes."""
    data = Path(path).read_bytes()[:200000]
    code = 76  # utf-8
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        cut_at_end = error.start > len(data) - 4
        text, code = data.decode("utf-8" if cut_at_end else "cp1252", "replace"), 76 if cut_at_end else 1
    try:
        mark = csv.Sniffer().sniff("\n".join(text.splitlines()[:30]), ";,\t|").delimiter
    except csv.Error:
        mark = ";" if text.count(";") > text.count(",") else ","
    return f"--infilter=CSV:{ord(mark)},34,{code},1"


def column(letters):
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - 64
    return number


def sheet_width(root, drawing=0):
    """Ancho de lo que tiene la hoja, en puntos."""
    last = drawing
    for cell in root.iter(MAIN + "c"):
        if len(cell):
            last = max(last, column(re.match(r"[A-Z]+", cell.get("r", "A"))[0]))
    plain = root.find(MAIN + "sheetFormatPr")
    normal = float(plain.get("defaultColWidth", 0) or 0) if plain is not None else 0
    widths = dict.fromkeys(range(1, last + 1), normal or 9.1)
    for item in root.iter(MAIN + "col"):
        for number in range(int(item.get("min")), min(int(item.get("max")), last) + 1):
            widths[number] = 0 if item.get("hidden") in ("1", "true") else float(item.get("width", 9.1))
    return sum(widths.values()) * 5.35


def fit_sheet(data, drawing=0):
    """Ajusta la hoja al ancho del papel, si su autor no lo había configurado."""
    root = etree.fromstring(data)
    setup, props = root.find(MAIN + "pageSetup"), root.find(MAIN + "sheetPr")
    page = props.find(MAIN + "pageSetUpPr") if props is not None else None
    if page is not None and page.get("fitToPage") in ("1", "true") or setup is not None and setup.get("scale", "100") != "100":
        return data
    wide = sheet_width(root, drawing)
    if props is None:
        props = etree.Element(MAIN + "sheetPr")
        root.insert(0, props)
    if page is None:
        page = etree.SubElement(props, MAIN + "pageSetUpPr")
    page.set("fitToPage", "1")
    if setup is None:
        setup = etree.Element(MAIN + "pageSetup")
        later = next((n for n, child in enumerate(root) if etree.QName(child).localname in AFTER_SETUP), len(root))
        root.insert(later, setup)
        setup.set("paperSize", "9")
    if wide > 530 and "orientation" not in setup.attrib:
        setup.set("orientation", "landscape")
    setup.set("fitToWidth", str(max(1, math.ceil(wide / 1700))))  # muy ancha: varias hojas, antes que letra ilegible
    setup.set("fitToHeight", "0")
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def drawing_columns(book, name):
    """Hasta qué columna llegan los gráficos y las fotos de la hoja."""
    links = f"{Path(name).parent.as_posix()}/_rels/{Path(name).name}.rels"
    if links not in book.namelist():
        return 0
    last = 0
    for target in re.findall(r'Target="([^"]*drawings/drawing[^"]*)"', book.read(links).decode("utf-8")):
        file = "xl/drawings/" + target.rsplit("/", 1)[-1]
        if file in book.namelist():
            for anchor in etree.fromstring(book.read(file)).iter("{*}to"):
                last = max(last, int(anchor.findtext("{*}col") or 0) + 1)
    return last


def fit_book(source, target):
    with zipfile.ZipFile(source) as book, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as copy:
        for item in book.infolist():
            data = book.read(item)
            if re.fullmatch(r"xl/worksheets/[^/]+\.xml", item.filename):
                data = fit_sheet(data, drawing_columns(book, item.filename))
            copy.writestr(item, data)


# --- letras que faltan ---
def installed_fonts():
    names = set()
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as key:
                for n in range(winreg.QueryInfoKey(key)[1]):
                    for name in re.sub(r"\s*\(.*?\)$", "", winreg.EnumValue(key, n)[0]).split(" & "):
                        names.add(name.strip().lower())
        except OSError:
            pass
    return names


def missing_fonts(path):
    """Letras que usa el documento y no están en esta PC. En su lugar sale una parecida."""
    kind = Path(path).suffix[1:].lower()
    if kind not in ("docx", "pptx"):
        return []
    used = set()
    with zipfile.ZipFile(path) as package:
        names = package.namelist()
        embedded = set()
        for name in names:
            if kind == "docx" and re.fullmatch(r"word/(document|header\d*|footer\d*)\.xml", name):
                used |= set(re.findall(r'w:ascii="([^"]+)"', package.read(name).decode("utf-8", "replace")))
            elif kind == "pptx" and re.fullmatch(r"ppt/slides/slide\d+\.xml", name):
                used |= set(re.findall(r'<a:latin typeface="([^"+][^"]*)"', package.read(name).decode("utf-8", "replace")))
        if kind == "docx" and "word/fontTable.xml" in names:
            table = package.read("word/fontTable.xml").decode("utf-8", "replace")
            embedded = {font for font, inside in re.findall(r'<w:font w:name="([^"]+)">(.*?)</w:font>', table, re.S) if "embedRegular" in inside}
        if kind == "pptx" and "ppt/presentation.xml" in names:
            embedded = set(re.findall(r'<p:embeddedFont><p:font typeface="([^"]+)"', package.read("ppt/presentation.xml").decode("utf-8", "replace")))
    ready = installed_fonts()
    has = lambda font: any(name == font.lower() or name.startswith(font.lower() + " ") for name in ready)
    return sorted(font for font in used - embedded if not has(font))


def to_pdf(source, target, step=lambda share: None):
    """Convierte y deja el PDF en `target`."""
    source, target = Path(source), Path(target)
    program()
    if is_locked(source):
        raise Locked
    kind = source.suffix[1:].lower()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        work = Path(temporary)
        ready, start = source, 0
        if kind in SHEETS:
            if kind != "xlsx":
                (work / "libro").mkdir()
                ready = call(source, "xlsx", work / "libro", lambda share: step(share * .4), [csv_filter(source)] if kind == "csv" else [])
                start = .4
            fitted = work / "hoja.xlsx"
            fit_book(ready, fitted)
            ready = fitted
        (work / "pdf").mkdir()
        made = call(ready, "pdf", work / "pdf", lambda share: step(start + share * (1 - start)))
        made.replace(target) if made.drive == target.drive else target.write_bytes(made.read_bytes())
    return target
