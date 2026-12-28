"""Prepara el paquete de Office: una copia recortada de LibreOffice (MPL 2.0) que solo sirve para convertir.
Uso: python tools/make_office.py CARPETA_DE_LIBREOFFICE [DESTINO]
La carpeta sale de: msiexec /a LibreOffice.msi /qn TARGETDIR=CARPETA  (extrae sin instalar)."""
import os
import re
import shutil
import sys
from pathlib import Path

DROP = [  # nada de esto participa al convertir
    r"help/", r"readmes/", r"Fonts/(?!opens|Liberation|Carlito|Caladea)", r"System(64)?/", r"presets/gallery", r".*\.msi$",
    r"share/registry/res/(?!.*_(en|es)[_.-])", r"program/resource/(?!en|es/)", r"program/python-core", r"program/classes/", r"program/.*\.(py|jar|ini\.bak)$", r"program/wizards/",
    r"share/extensions/(?!dict-es/|dict-en/|package)", r"share/extensions/dict-(es|en)/(?!hyph|dictionaries\.xcu|META-INF|manifest|description\.xml)",
    r"share/(gallery|template|wizards|autotext|basic|Scripts|xslt|autocorr|tipoftheday|classification|firebird|labels|numbertext|fingerprint|theme_definitions|emojiconfig|palette|skia|xpdfimport|autotext|wordbook)/",
    r"share/config/(images_|wizard)",
    r"program/(xpdfimport|quickstart|senddoc|unopkg|odbcconfig|gengal|regmerge|regview|uno|ui-previewer|minidump_upload|python)\.(exe|com|bin)$",
]


def make(source, target):
    pattern = re.compile("|".join(DROP), re.I)
    total = 0
    for folder, _, files in os.walk(source):
        for name in files:
            path = Path(folder, name)
            inside = path.relative_to(source).as_posix()
            if pattern.match(inside):
                continue
            total += path.stat().st_size
            inside = re.sub(r"^Fonts/", "share/fonts/truetype/", inside)  # así las usa sin instalarlas en Windows
            (target / inside).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target / inside)
    return total


if __name__ == "__main__":
    destination = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(os.environ["LOCALAPPDATA"]) / "Convertigato" / "office"
    if destination.exists():
        sys.exit(f"Ya existe {destination}")
    print(f"{make(Path(sys.argv[1]), destination) / 1e6:.0f} MB en {destination}")
