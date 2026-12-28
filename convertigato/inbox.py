"""Una sola ventana: si la app ya está abierta, le deja los archivos nuevos en un buzón."""
import ctypes
import hashlib
import itertools
import json
import threading
import time
import uuid

from .settings import DATA

BOX = DATA / "entrada"
TURN = itertools.count()  # desempata dos avisos del mismo instante


def first_one():
    """True si no hay otra ventana abierta. Windows suelta el candado al cerrar."""
    name = hashlib.sha1(str(DATA).lower().encode()).hexdigest()[:12]
    first_one.lock = ctypes.WinDLL("kernel32", use_last_error=True).CreateMutexW(None, False, f"Local\\bee17.Convertigato.{name}")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def leave(task, paths, box=BOX):
    box.mkdir(parents=True, exist_ok=True)
    draft = box / f"{time.time_ns()}-{next(TURN):06}-{uuid.uuid4().hex}.tmp"
    draft.write_text(json.dumps({"task": task, "paths": paths}), "utf-8")
    draft.replace(draft.with_suffix(".json"))


def collect(box=BOX):
    """Junta lo que haya llegado: [(tarea, [rutas])], en orden."""
    groups = {}
    for note in sorted(box.glob("*.json")):
        try:
            data = json.loads(note.read_text("utf-8"))
            groups.setdefault(data["task"], []).extend(data["paths"])
        except (OSError, ValueError, KeyError):
            pass
        note.unlink(missing_ok=True)
    return list(groups.items())


def watch(receive, closing, box=BOX):
    def loop():
        while not closing.wait(.25):
            if next(box.glob("*.json"), None):
                time.sleep(.45)  # el Explorador abre un proceso por cada archivo elegido
                for task, paths in collect(box):
                    receive(task, paths)
    threading.Thread(target=loop, daemon=True).start()
