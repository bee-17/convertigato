"""Junta el programa ya armado con la parte de Office y crea dist/Convertigato.zip.
Uso: python tools/make_release.py [CARPETA_DE_OFFICE]   (después de tools/build_exe.py)"""
import hashlib
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
from convertigato import __version__  # noqa: E402
from convertigato.settings import DATA  # noqa: E402

app = ROOT / "dist" / __version__ / "Convertigato"
office = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA / "office"
target = ROOT / "dist" / "Convertigato.zip"
PACKED = {".onnx", ".onnx_data", ".webp", ".png", ".zip", ".jpg"}  # ya casi no se encogen

files = [(path, Path("Convertigato") / path.relative_to(app)) for path in app.rglob("*") if path.is_file()]
files += [(path, Path("Convertigato/office") / path.relative_to(office)) for path in office.rglob("*") if path.is_file() and "__pycache__" not in path.parts]
files.append((ROOT / "tools" / "instrucciones.txt", Path("Convertigato/LÉEME.txt")))
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as pack:
    for path, name in files:
        pack.write(path, name.as_posix(), zipfile.ZIP_DEFLATED, 1 if path.suffix in PACKED else 6)
with target.open("rb") as data:
    print(len(files), "archivos,", target.stat().st_size // 1_000_000, "MB, sin comprimir", sum(path.stat().st_size for path, _ in files) // 1_000_000, "MB")
    print("SHA-256", hashlib.file_digest(data, "sha256").hexdigest())
print("ruta más larga", max(len(str(name)) for _, name in files))
