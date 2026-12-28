"""Lo que está copiado: una captura o archivos. Solo se mira cuando la persona lo pide."""
import logging
import time
from datetime import datetime
from pathlib import Path

from .settings import DATA

SHOTS = DATA / "capturas"  # copias de paso; el resultado va a la carpeta elegida


def _data(data):
    if data is None:
        from System.Windows.Forms import Clipboard
        data = Clipboard.GetDataObject()
    return data


def waiting(data=None):
    """"files", "image" o None, sin leer el contenido. En el hilo de la ventana."""
    try:
        data = _data(data)
        return next((name for name, form in (("files", "FileDrop"), ("image", "Bitmap")) if data and data.GetDataPresent(form)), None)
    except Exception:  # otra app lo está usando en ese momento
        logging.warning("No se pudo mirar lo copiado")
        return None


def take(data=None, folder=None, lang="es"):
    """Las rutas de lo copiado. Una captura se guarda antes como PNG."""
    try:
        data, kind = _data(data), waiting(data)
        if kind == "files":
            return [str(path) for path in data.GetData("FileDrop") or ()]
        if kind != "image":
            return []
        from System.Drawing.Imaging import ImageFormat
        folder = Path(folder or SHOTS)
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.png"):
            if time.time() - old.stat().st_mtime > 86400:
                old.unlink(missing_ok=True)
        path = folder / f"{'Captura' if lang == 'es' else 'Screenshot'} {datetime.now():%Y-%m-%d %H.%M.%S}.png"
        data.GetData("Bitmap").Save(str(path), ImageFormat.Png)
        return [str(path)]
    except Exception:
        logging.exception("No se pudo usar lo copiado")
        return []
