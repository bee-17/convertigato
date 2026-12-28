"""Crea Convertigato/Convertigato.exe en dist/<versión>, o en la carpeta que se indique."""
import importlib.metadata
import importlib.util
import shutil
import sys
import tempfile
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
from convertigato import __version__  # noqa: E402

TARGET = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / __version__

with tempfile.TemporaryDirectory() as work:
    PyInstaller.__main__.run([
        str(ROOT / "app.py"), "--name=Convertigato", "--onedir", "--windowed", "--noconfirm", "--noupx", "--log-level=WARN",
        f"--icon={ROOT / 'web' / 'icon.ico'}", f"--distpath={TARGET}", f"--workpath={work}", f"--specpath={work}",
        f"--add-data={ROOT / 'web'};web", f"--add-data={ROOT / 'modelos'};modelos", "--collect-data=docx", "--collect-data=pptx", "--collect-all=winrt", "--exclude-module=tkinter", "--exclude-module=pandas"])

# Licencias de todo lo que va dentro, junto al programa.
APP = TARGET / "Convertigato"
for file in (APP / "_internal" / "cv2").glob("opencv_videoio_ffmpeg*.dll"):  # solo sirve para video
    file.unlink()
NOT_SHIPPED = {"pip", "setuptools", "pytest", "pluggy", "iniconfig", "pygments", "colorama", "packaging", "pefile", "altgraph",
               "pyinstaller-hooks-contrib", "pywin32-ctypes"}
shutil.copy(ROOT / "tools" / "Convertigato.exe.config", APP)
(APP / "licencias").mkdir(exist_ok=True)
shutil.copy(ROOT / "LICENSE", APP / "LICENSE.txt")
shutil.copy(ROOT / "tools" / "creditos.txt", APP / "licencias" / "LEEME.txt")
shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", APP / "licencias" / "Python.txt")
shutil.copy(ROOT / "web" / "fonts" / "OFL.txt", APP / "licencias" / "Fredoka.txt")
(APP / "licencias" / "Modelos de recorte.txt").write_text("BiRefNet, de Peng Zheng y otros. Licencia MIT: https://github.com/ZhengPeng7/BiRefNet\nSAM 2.1, de Meta. Licencia Apache-2.0: https://github.com/facebookresearch/sam2\nISNet (DIS), de Xuebin Qin y otros. Licencia Apache-2.0: https://github.com/xuebinqin/DIS\n", "utf-8")
for name in ("LICENSE", "ThirdPartyNotices.txt"):  # ONNX Runtime las trae en otro lugar
    shutil.copy(Path(importlib.util.find_spec("onnxruntime").origin).parent / name, APP / "licencias" / f"onnxruntime-{Path(name).stem}.txt")
for package in importlib.metadata.distributions():
    name = package.metadata["Name"]
    if name.lower() in NOT_SHIPPED:
        continue
    texts = [file for file in package.files or []
             if ".dist-info" in str(file) and any(word in file.name.lower() for word in ("licen", "copying", "notice"))]
    for number, file in enumerate(texts):
        shutil.copy(file.locate(), APP / "licencias" / f"{name}{f'-{number + 1}' if number else ''}.txt")
    if not texts:
        print("sin texto de licencia:", name, package.metadata.get("License-Expression") or package.metadata.get("License"))
