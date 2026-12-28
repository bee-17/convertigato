"""Preferencias guardadas entre sesiones."""
import ctypes
import json
import locale
import os
from pathlib import Path

DATA = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Convertigato"
CHOICES = {"lang": ("es", "en"), "theme": ("auto", "light", "dark"), "where": ("folder", "beside"),
           "image": ("png", "jpg", "webp"), "dpi": (150, 300), "zip": ("soft", "medium", "strong"),
           "place": ("bottom", "corner", "top"), "count": ("plain", "of"), "cover": ("all", "skip"),
           "look": ("diagonal", "tiled"), "strength": ("soft", "medium", "strong"),
           "back": ("clear", "white", "pink", "mint", "lilac", "black"), "frame": ("same", "square"), "shade": ("none", "soft"),
           "scan": ("color", "gray", "ink", "photo"),
           "open": (True, False), "notify": (True, False), "menu": (True, False),
           "floating": (True, False), "startup": (True, False)}


def documents():
    buffer = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buffer)  # 5: Documentos
    return Path(buffer.value) if buffer.value else Path.home() / "Documents"


def defaults():
    spanish = (locale.getlocale()[0] or "").lower().startswith(("es", "spanish"))
    return {"folder": str(documents() / "Convertigato"), "where": "folder", "image": "png", "dpi": 150, "zip": "medium",
            "place": "bottom", "count": "plain", "cover": "all", "look": "diagonal", "strength": "soft",
            "back": "clear", "frame": "same", "shade": "none", "scan": "color",
            "open": False, "notify": True, "menu": False, "floating": False, "startup": False, "spot": [], "used": {}, "cat": "", "theme": "auto", "lang": "es" if spanish else "en", "recipes": None}


def load(path=DATA / "settings.json"):
    from . import recipes
    values = read(path)
    values["recipes"] = recipes.defaults(values["lang"]) if values["recipes"] is None else recipes.clean_all(values["recipes"])
    return values


def read(path=DATA / "settings.json"):
    values = defaults()
    try:
        saved = json.loads(Path(path).read_text("utf-8"))
    except (OSError, ValueError):
        return values
    if isinstance(saved, dict):
        for name, options in CHOICES.items():
            if saved.get(name) in options and type(saved[name]) is type(values[name]):
                values[name] = saved[name]
        if isinstance(saved.get("folder"), str) and saved["folder"]:
            values["folder"] = saved["folder"]
        spot = saved.get("spot")  # dónde dejó a Calicó en el escritorio
        if isinstance(spot, list) and len(spot) == 2 and all(type(n) is int for n in spot):
            values["spot"] = spot
        if isinstance(saved.get("cat"), str):  # el nombre de tu gata, si no quieres que se llame Calicó
            values["cat"] = saved["cat"].strip()[:20]
        used = saved.get("used")  # cuántas veces se hizo cada cosa con cada tipo de archivo
        if isinstance(used, dict):
            values["used"] = {group: {task: n for task, n in counts.items() if type(n) is int} for group, counts in used.items() if isinstance(counts, dict)}
        # si las borró todas, se queda sin ninguna
        if isinstance(saved.get("recipes"), list):
            values["recipes"] = saved["recipes"]
    return values


def named(text, values):
    """El texto con el nombre que le pusiste a la gatita."""
    return text.replace("Calicó", values["cat"]).replace("Calico", values["cat"]) if values["cat"] else text


def save(values, path=DATA / "settings.json"):
    """Escribe aparte y reemplaza, para no dejar el archivo a medias."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(values, ensure_ascii=False, indent=2), "utf-8")
    draft.replace(path)
