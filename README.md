# Convertigato

App de escritorio para Windows que convierte, ordena y limpia documentos y fotos sin subirlos a internet. La atiende Calicó, una gatita en su caja. Python, pywebview y JavaScript.

**[Conócela y prueba sus demos](https://bee-17.github.io/convertigato/)** · [English page](https://bee-17.github.io/convertigato/en/)

![Convertigato con un PDF convertido a Word y una foto en espera](docs/img/app-es.webp)

## Descargar

1. Baja **[Convertigato.zip](https://github.com/bee-17/convertigato/releases/latest/download/Convertigato.zip)** (670 MB).
2. Extrae la carpeta completa. Necesitas unos 2 GB libres.
3. Abre `Convertigato.exe`. No se instala y funciona sin internet.
4. Si aparece «Windows protegió su PC», es porque la app no tiene firma digital: toca «Más información» y «Ejecutar de todas formas». Con el Control inteligente de aplicaciones de Windows 11 activado puede que no abra.

Funciona en Windows 10 y 11 de 64 bits. ¿Algo falló? [Cuéntamelo en este formulario](https://forms.gle/Mt98GQeuzUczXLnV8).

## Qué hace

- **Convierte** PDF y fotos a Word, PowerPoint, Excel, imágenes o texto; y Word, PowerPoint, Excel y fotos a PDF.
- **Ordena** PDF: une, divide, comprime y acomoda las hojas en una mesa.
- **Deja listo** el documento: numera, pone marca de agua, firma y contraseña.
- **Escanea** la foto de una hoja: la endereza y le quita las sombras.
- **Quita fondos** y deja elegir objeto por objeto.
- **Tapa datos personales** eliminándolos del archivo.
- Junta varios pasos en **recetas** de un solo botón.
- Calicó puede vivir en el escritorio, recibir archivos arrastrados y aparecer en el clic derecho de Windows.
- Tiene tema claro y oscuro, en español e inglés.

## Cómo está hecho

| Archivo | Trabajo |
| --- | --- |
| `convertigato/motor.py` | De PDF a Word editable: párrafos, listas, tablas e índice |
| `convertigato/report.py` | Compara el resultado con el original y señala qué revisar |
| `convertigato/jobs.py`, `tasks.py` | La cola y lo que hace cada herramienta |
| `convertigato/recipes.py` | Varios pasos en un botón |
| `convertigato/office.py` | Word, PowerPoint y Excel a PDF, con LibreOffice sin conexión |
| `convertigato/cutout.py` | Quitar fondo con BiRefNet o ISNet, y objetos con SAM 2.1 |
| `convertigato/scan.py`, `signature.py` | Escáner y firma, con OpenCV |
| `convertigato/privacy.py`, `ocr.py` | Buscar y borrar datos; leer texto de fotos |
| `convertigato/floating.py`, `bubble.py`, `layer.py` | Calicó en el escritorio |
| `convertigato/shell.py`, `inbox.py` | El clic derecho de Windows |
| `convertigato/api.py` | Puente entre la ventana y Python |
| `web/` | Interfaz, sin frameworks |

## Ejecutar desde el código

Necesita Python 3.11 en Windows de 64 bits y unos 400 MB para los modelos.

```
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python tools\get_model.py
.venv\Scripts\python app.py
.venv\Scripts\python -m pytest
.venv\Scripts\python tools\build_page.py
```

`tools/make_office.py` prepara la copia recortada de LibreOffice y `tools/build_exe.py` arma el programa. `tools/make_release.py` junta todo en el .zip de descarga. `tools/build_page.py` crea `docs/` a partir de `page/`.

La firma que coloca es una imagen: no reemplaza a una firma digital con certificado.

## Licencia

Copyright © 2026 bee-17. Es software libre con licencia [AGPL-3.0](LICENSE): puedes usarlo, modificarlo y compartirlo si mantienes los créditos y compartes también el código. Se ofrece sin garantía.

El nombre «Convertigato» y su icono identifican a la versión original: si publicas una modificada, ponle los tuyos. PyMuPDF, LibreOffice, OpenCV, BiRefNet, ISNet, SAM 2.1 y las demás piezas conservan sus licencias; están en [tools/creditos.txt](tools/creditos.txt).
