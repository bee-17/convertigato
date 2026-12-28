"""Ventana de Convertigato. Ejecutar con: python app.py [--task word] [archivos]"""
import argparse
import ctypes
import logging
import os
import sys
from pathlib import Path

from convertigato import inbox
from convertigato.settings import DATA

WEB = Path(__file__).parent / "web"


def main():
    if sys.stdout is None:  # sin consola, un print suelto cerraría la app
        sys.stdout = sys.stderr = open(os.devnull, "w")
    options = argparse.ArgumentParser()
    options.add_argument("--task", default="")
    options.add_argument("--quiet", action="store_true")  # solo Calicó, sin abrir la ventana
    options.add_argument("paths", nargs="*")
    asked, _ = options.parse_known_args()
    alone = inbox.first_one()
    if alone:
        inbox.collect()  # restos de una sesión anterior
    if asked.quiet and not alone:
        return
    if asked.paths or not alone:
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        inbox.leave(asked.task, [str(Path(path).resolve()) for path in asked.paths])
    if not alone:
        return

    import webview
    from webview.dom import DOMEventHandler

    from convertigato.api import Api

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("bee17.Convertigato")  # ícono propio en la barra
    DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=DATA / "registro.log", filemode="w", level=logging.WARNING, encoding="utf-8",
                        format="%(asctime)s %(message)s")
    api = Api()
    hidden = asked.quiet and api._settings["floating"]
    window = webview.create_window("Convertigato", str(WEB / "index.html"), js_api=api, width=1020, height=900,
                                   min_size=(420, 560), hidden=hidden, background_color="#c9eadb")
    api._window = window
    window.events.loaded += lambda: window.dom.document.on("drop", DOMEventHandler(api._on_drop, prevent_default=True))
    window.events.loaded += api._float
    window.events.closing += api._on_closing
    window.events.closed += api._close
    webview.start(icon=str(WEB / "icon.ico"))


if __name__ == "__main__":
    main()
