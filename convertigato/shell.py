"""Convertigato en el clic derecho y en «Abrir con». Solo toca el registro de esta persona (HKCU)."""
import ctypes
import subprocess
import sys
import winreg
from pathlib import Path

from . import office
from .settings import named

CLASSES = r"Software\Classes"
NAME = "Convertigato"
FILE = "Convertigato.Archivo"
COMMON = (".jpg", ".jpeg", ".png", ".webp")
IMAGES = COMMON + (".heic", ".heif", ".avif", ".gif", ".bmp", ".tif", ".tiff")
WORD = tuple("." + kind for kind in office.WORD)
OFFICE = tuple("." + kind for kind in office.KINDS)
VERBS = {
    "es": {"scan": "Escanear hoja", "bare": "Quitar el fondo", "number": "Numerar páginas", "stamp": "Poner marca de agua", "lock": "Poner o quitar contraseña", "desk": "Ordenar páginas", "sign": "Firmar", "word": "Convertir a Word", "img": "Convertir a imágenes", "text": "Sacar el texto", "hide": "Tapar datos personales", "zip": "Comprimir PDF", "cut": "Dividir PDF", "join": "Unir PDF",
           "ppt": "Convertir a PowerPoint", "xls": "Pasar tablas a Excel", "pdf": "Convertir a PDF", "open": "Más opciones con Calicó"},
    "en": {"scan": "Scan page", "bare": "Remove background", "number": "Number pages", "stamp": "Add watermark", "lock": "Add or remove password", "desk": "Arrange pages", "sign": "Sign", "word": "Convert to Word", "img": "Convert to images", "text": "Get the text", "hide": "Hide personal data", "zip": "Compress PDF", "cut": "Split PDF", "join": "Join PDFs",
           "ppt": "Convert to PowerPoint", "xls": "Tables to Excel", "pdf": "Convert to PDF", "open": "More options with Calico"},
}


def program():
    """Con qué se abre: el .exe, o Python mientras se desarrolla."""
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [str(Path(sys.executable).with_name("pythonw.exe")), str(Path(__file__).parents[1] / "app.py")]


def write(path, value="", **others):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, f"{CLASSES}\\{path}") as key:
        winreg.SetValueEx(key, None, 0, winreg.REG_SZ, value)
        for name, text in others.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, text)


def delete(path):
    """Borra una clave nuestra con todo lo que tiene dentro."""
    full = f"{CLASSES}\\{path}"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, full) as key:
            children = [winreg.EnumKey(key, n) for n in range(winreg.QueryInfoKey(key)[0])]
    except FileNotFoundError:
        return
    for child in children:
        delete(f"{path}\\{child}")
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, full)


def verbs_for(ending):
    if ending == ".pdf":
        return "word", "text", "ppt", "xls", "img", "zip", "cut", "join", "desk", "number", "stamp", "sign", "lock", "hide", "open"
    if ending in OFFICE:
        return ("pdf", "img", "text") + (("xls",) if ending in WORD else ()) + ("join", "lock", "open")
    return ("word", "text", "pdf", "scan", "bare", "ppt", "img") + (("sign", "stamp", "hide") if ending in COMMON else ()) + ("open",)


def has_program(path):
    """Si algún programa, aparte de este, abre ese tipo de archivo."""
    path = Path(path)
    if path.is_dir():
        return True
    name, size = ctypes.create_unicode_buffer(300), ctypes.c_ulong(300)
    missing = ctypes.windll.shlwapi.AssocQueryStringW(0x400, 20, path.suffix.lower(), None, name, ctypes.byref(size))  # 0x400: sin contar «desconocido»; 20: el ProgID
    return not missing and name.value not in ("", FILE)


def install(values, icon):
    remove(refresh=False)
    start = subprocess.list2cmdline(program())
    names = {verb: named(text, values) for verb, text in VERBS[values["lang"]].items()}
    for ending in (".pdf",) + IMAGES + OFFICE:
        menu = f"SystemFileAssociations\\{ending}\\shell\\{NAME}"
        write(menu, MUIVerb=NAME, Icon=str(icon), SubCommands="")
        verbs = verbs_for(ending)
        for number, verb in enumerate(verbs):
            write(f"{menu}\\shell\\{number:02}{verb}", MUIVerb=names[verb])
            option = "" if verb == "open" else f" --task {verb}"
            write(f"{menu}\\shell\\{number:02}{verb}\\command", f'{start}{option} "%1"')
        if ending not in (".pdf",) + COMMON:  # donde no hay otro programa, Windows abriría los resultados con Convertigato mismo
            continue
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, f"{CLASSES}\\{ending}\\OpenWithProgids") as key:
            winreg.SetValueEx(key, FILE, 0, winreg.REG_NONE, b"")
    write(FILE, NAME)
    write(f"{FILE}\\Application", ApplicationName=NAME, ApplicationIcon=str(icon))
    write(f"{FILE}\\DefaultIcon", str(icon))
    write(f"{FILE}\\shell\\open\\command", f'{start} "%1"')
    changed()


def remove(refresh=True):
    for ending in (".pdf",) + IMAGES + OFFICE:
        delete(f"SystemFileAssociations\\{ending}\\shell\\{NAME}")
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{CLASSES}\\{ending}\\OpenWithProgids", 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, FILE)
        except FileNotFoundError:
            pass
    delete(FILE)
    if refresh:
        changed()


def startup(wanted):
    """Que Calicó salga al escritorio al encender la PC."""
    path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
        if wanted:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(program()) + " --quiet")
        else:
            try:
                winreg.DeleteValue(key, NAME)
            except FileNotFoundError:
                pass


def changed():
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # avisa al Explorador
