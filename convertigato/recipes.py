"""Las recetas de Calicó: varios pasos en un solo botón. Siempre terminan en PDF."""
import re
import uuid

from .settings import CHOICES

ORDER = ("zip", "number", "stamp", "lock")  # se comprime antes de escribir, para que números y marca queden nítidos
MOST = 6


def defaults(lang):
    spanish = lang == "es"
    return [
        {"id": "lab", "name": "Entregar lab" if spanish else "Hand in lab", "join": True, "zip": "soft", "number": {"place": "corner", "count": "plain", "cover": "skip"}, "stamp": None, "lock": False, "uses": 0},
        {"id": "draft", "name": "Mandar borrador" if spanish else "Send a draft", "join": False, "zip": None, "number": None, "stamp": {"text": "BORRADOR" if spanish else "DRAFT", "look": "diagonal", "strength": "soft"}, "lock": False, "uses": 0},
    ]


def pick(values, names):
    values = values if isinstance(values, dict) else {}
    return {name: values.get(name) if values.get(name) in CHOICES[name] else CHOICES[name][0] for name in names}


def clean(raw):
    """La receta con solo lo que se entiende, o None si no sirve."""
    if not isinstance(raw, dict) or not isinstance(raw.get("name"), str) or not raw["name"].strip():
        return None
    stamp = raw.get("stamp") if isinstance(raw.get("stamp"), dict) else None
    text = str(stamp.get("text") or "").strip()[:60] if stamp else ""
    recipe = {
        "id": raw["id"] if isinstance(raw.get("id"), str) and re.fullmatch(r"\w{1,40}", raw["id"]) else uuid.uuid4().hex[:8],
        "name": " ".join(raw["name"].split())[:24],
        "join": raw.get("join") is True,
        "zip": raw.get("zip") if raw.get("zip") in CHOICES["zip"] else None,
        "number": pick(raw["number"], ("place", "count", "cover")) if raw.get("number") else None,
        "stamp": {"text": text, **pick(stamp, ("look", "strength"))} if text else None,
        "lock": raw.get("lock") is True,
        "uses": raw["uses"] if type(raw.get("uses")) is int else 0,
    }
    return recipe if recipe["join"] or steps(recipe) else None


def clean_all(raw):
    found = {}
    for recipe in filter(None, map(clean, raw)):
        found.setdefault(recipe["id"], recipe)
    return list(found.values())[:MOST]


def steps(recipe):
    return [name for name in ORDER if recipe[name]]


def file_name(text):
    """Un nombre que Windows acepte."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", text)
    text = " ".join(re.sub(r"\.pdf$", "", text.strip(), flags=re.I).split()).rstrip(". ")[:120]
    return f"{text}_" if re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", text) else text
