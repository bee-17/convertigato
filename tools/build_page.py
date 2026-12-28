"""Crea docs/: la página en español e inglés. Los íconos salen de la app y las demos de page/demos.js."""
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).parents[1]
DOCS = ROOT / "docs"
COLORS = {"word": "#3b74c4", "text": "#2f7f9e", "pdf": "#d9534a", "scan": "#7b6a1e", "bare": "#b0478f", "ppt": "#c9502c", "xls": "#1d7d4f", "img": "#8a63b8", "zip": "#c2456f",
          "cut": "#c2621b", "desk": "#5a63b5", "number": "#4a7a2e", "stamp": "#2b7fa8", "sign": "#8a5a2b", "lock": "#6b4a94", "hide": "#4d5663", "join": "#1f8577"}
CAT = "https://commons.wikimedia.org/wiki/File:Calico_cat_thinking_about_her_life_decisions.jpg"
COFFEE = "https://commons.wikimedia.org/wiki/File:Coffee_and_cookies_(Unsplash).jpg"

TEXTS = {
    "es": {
        "path": "", "root": "", "other": "en", "other_path": "en/", "other_name": "English",
        "title": "Convertigato: convierte documentos y fotos sin salir de tu PC",
        "description": "App para Windows con 17 herramientas para documentos y fotos, atendida por una gatita. Todo ocurre en tu computadora, sin internet.",
        "nav_tools": "Herramientas", "nav_inside": "Por dentro",
        "h1": "Tus archivos, como los necesitas, sin salir de tu PC",
        "lead": "Convertigato es una app para Windows. Calicó, la gatita de la caja, recibe tus documentos y fotos y te los devuelve convertidos, ordenados o firmados.",
        "get": "Descargar para Windows", "how": "Ver los pasos", "nav_get": "Descargar",
        "size": "Gratis · .zip de 670 MB · Windows 10 y 11 de 64 bits",
        "down_title": "Cómo descargarlo", "down_lead": "No se instala: es una carpeta que abres y listo. Ya trae todo lo que necesita para trabajar sin internet.",
        "down_steps": [("Descarga el .zip", "Pesa 670 MB porque lleva dentro sus modelos y la parte que entiende Word, PowerPoint y Excel."),
            ("Extrae la carpeta", "Clic derecho en Convertigato.zip y «Extraer todo». Necesitas unos 2 GB libres. No lo abras desde dentro del .zip."),
            ("Abre Convertigato.exe", "Está dentro de la carpeta, junto a la carita de Calicó. La primera vez puede tardar un poquito."),
            ("Si Windows pregunta", "Puede decir «Windows protegió su PC», porque la app no tiene firma digital. Si la bajaste de aquí, toca «Más información» y «Ejecutar de todas formas».")],
        "down_more": [("¿Y si Windows no me deja abrirla?", "Algunas PC con Windows 11 tienen activado el Control inteligente de aplicaciones, que bloquea programas sin firma. En ese caso la app no abrirá. No te recomiendo apagar esa protección solo por esto."),
            ("¿Cómo la tengo a mano?", "Clic derecho en Convertigato.exe, «Mostrar más opciones», «Enviar a» y «Escritorio». En Ajustes también puedes poner a Calicó en el escritorio o en el clic derecho de Windows."),
            ("¿Cómo la actualizo o la quito?", "Para actualizar, descarga el .zip nuevo y reemplaza la carpeta; tus preferencias se quedan. Para quitarla, apaga en Ajustes el clic derecho y el inicio con la PC, cierra la app y borra la carpeta. Tus archivos convertidos no se tocan."),
            ("¿Algo no funciona?", "<a href=\"https://forms.gle/Mt98GQeuzUczXLnV8\">Cuéntamelo en este formulario</a>. Ayuda mucho saber qué archivo era y qué botón usaste.")],
        "hint": "Pruébalo: las opciones son las mismas de la app según el tipo de archivo. Aquí el trabajo es simulado y no se sube nada.",
        "tools_title": "17 cosas que sabe hacer", "tools_lead": "Siempre guarda una copia nueva. Tu archivo original no se toca.",
        "groups": [
            ("Convertir", [("word", "A Word", "De PDF o foto a un documento que puedes seguir editando, con sus listas, tablas e índice."), ("ppt", "A PowerPoint", "Tus fotos o las páginas de un PDF, una por diapositiva."), ("xls", "A Excel", "Saca solo las tablas y pone cada una en su hoja."), ("pdf", "A PDF", "Desde Word, PowerPoint, Excel o fotos, listo para enviar."), ("img", "A imágenes", "Una imagen por página, o cambia el formato de tus fotos."), ("text", "Sacar texto", "Lee también fotos y documentos escaneados.")]),
            ("Ordenar", [("join", "Unir PDF", "Junta PDF, fotos y documentos de Office en un solo archivo."), ("desk", "Ordenar", "Una mesa con todas las hojas para moverlas, girarlas o quitarlas."), ("cut", "Dividir", "Por página, por rangos o en grupos."), ("zip", "Comprimir", "Baja el peso para que entre en un correo.")]),
            ("Dejar listo", [("number", "Numerar", "Elige dónde va el número y si la carátula cuenta."), ("stamp", "Marca de agua", "BORRADOR, tu nombre o lo que quieras escribir."), ("sign", "Firmar", "Toma tu firma de una foto y la coloca donde digas."), ("lock", "Contraseña", "Ponla a un PDF, o quítala si te la sabes.")]),
            ("Fotos y privacidad", [("scan", "Escanear", "Endereza la foto de una hoja y le quita las sombras."), ("bare", "Quitar fondo", "Recorta sola y te deja elegir objeto por objeto."), ("hide", "Tapar datos", "Busca nombres, DNI, celulares y correos, y los borra de verdad.")]),
        ],
        "pick_title": "Elige qué se queda", "pick_text": "La app reconoce cada objeto por separado. Toca uno para ponerlo o quitarlo de la foto. Estos recortes los hizo su motor.",
        "before_title": "Antes y después", "before_text": "Arrastra el control. A la izquierda está la foto original y a la derecha lo que devolvió la app.",
        "shots_title": "Así se ve", "shots": [("app-es", "La ventana principal, con un PDF ya convertido a Word y una foto en espera."), ("fondo-es", "Quitar fondo: la galleta marcada se agrega con un clic.")],
        "inside": "Lo que pasa dentro de la caja", "inside_lead": "La ventana está hecha con HTML, CSS y JavaScript sin frameworks. El trabajo pesado lo hace Python.",
        "steps": [
            ("Un Word que se puede editar", "Un PDF solo guarda dónde va cada letra. El motor junta las letras en párrafos, listas, tablas e índice, y escribe el documento de nuevo. Después compara los dos textos y avisa qué páginas conviene revisar."),
            ("Office sin tener Office", "Una copia recortada de LibreOffice trabaja escondida y sin conexión para pasar Word, PowerPoint y Excel a PDF."),
            ("Visión por computadora en tu PC", "BiRefNet recorta lo principal y SAM 2.1 reconoce cada objeto. Antes de empezar, la app mira la memoria y la tarjeta de video; si no alcanzan, usa ISNet, que es más ligero."),
            ("Un escáner que entiende la perspectiva", "OpenCV encuentra las cuatro esquinas de la hoja, calcula su proporción real, la endereza y limpia las sombras. Si se equivoca, mueves las esquinas a mano."),
            ("Recetas: varios pasos en un botón", "«Entregar lab» une los archivos, los comprime y los numera de una vez. Puedes crear las tuyas. Se comprime antes de escribir encima, para que los números queden nítidos."),
            ("Calicó en el escritorio", "Es una ventana transparente que recibe archivos arrastrados y los devuelve igual: tomas la hoja terminada y la sueltas en un correo o una carpeta. También aparece en el clic derecho de Windows."),
            ("Una cola que no se traba", "Las conversiones corren aparte de la ventana. Si un archivo falla, los demás siguen y Calicó te dice qué pasó."),
            ("Pruebas", "178 pruebas automáticas, más recorridos completos en la app ya armada antes de cada versión."),
        ],
        "private_title": "Tus archivos se quedan contigo",
        "private_text": "<p>Convertigato no sube tus documentos a ninguna parte y funciona sin conexión. Los modelos para fotos y la lectura de texto también trabajan en tu computadora.</p><p>«Tapar datos» no pone un rectángulo encima: elimina esa parte del archivo para que no se pueda copiar.</p>",
        "limits_title": "Lo que conviene saber",
        "limits": ["Es solo para Windows 10 y 11 de 64 bits, y pesa bastante porque lleva sus modelos dentro. Quitar fondos va mejor con 8 GB de memoria o más.", "La firma es una imagen. No reemplaza a una firma digital con certificado.", "De un documento escaneado recupera el texto, pero no siempre las negritas ni las imágenes.", "Un PDF con un diseño muy cargado puede necesitar retoques en Word."],
        "photos": f'Fotos de ejemplo de Wikimedia Commons, con licencia CC0: <a href="{CAT}">gata</a> y <a href="{COFFEE}">café con galletas</a>. La foto de la hoja es una simulación.',
        "rights": "BiRefNet, SAM 2.1, ISNet, PyMuPDF, LibreOffice y OpenCV pertenecen a sus autores. Convertigato es <a href=\"https://github.com/bee-17/convertigato\">código abierto</a>, con licencia AGPL-3.0.",
    },
    "en": {
        "path": "en/", "root": "../", "other": "es", "other_path": "../", "other_name": "Español",
        "title": "Convertigato: convert documents and photos without leaving your PC",
        "description": "A Windows app with 17 tools for documents and photos, run by a cat. Everything happens on your computer, with no internet.",
        "nav_tools": "Tools", "nav_inside": "Under the hood",
        "h1": "Your files, the way you need them, without leaving your PC",
        "lead": "Convertigato is a Windows app. Calico, the cat in the box, takes your documents and photos and gives them back converted, sorted or signed.",
        "get": "Download for Windows", "how": "See the steps", "nav_get": "Download",
        "size": "Free · 670 MB .zip · 64-bit Windows 10 and 11",
        "down_title": "How to download it", "down_lead": "Nothing to install: it's a folder you open and that's it. It already has everything it needs to work offline.",
        "down_steps": [("Download the .zip", "It's 670 MB because it carries its models and the part that understands Word, PowerPoint and Excel."),
            ("Extract the folder", "Right-click Convertigato.zip and choose “Extract all”. You need about 2 GB free. Don't open it from inside the .zip."),
            ("Open Convertigato.exe", "It's inside the folder, with Calico's little face. The first time may take a moment."),
            ("If Windows asks", "It may say “Windows protected your PC”, because the app has no digital signature. If you got it from here, choose “More info” and “Run anyway”.")],
        "down_more": [("What if Windows won't let me open it?", "Some Windows 11 PCs have Smart App Control turned on, which blocks unsigned programs. In that case the app won't open. I don't recommend turning that protection off just for this."),
            ("How do I keep it handy?", "Right-click Convertigato.exe, “Show more options”, “Send to” and “Desktop”. In Settings you can also put Calico on the desktop or in the Windows right-click menu."),
            ("How do I update or remove it?", "To update, download the new .zip and replace the folder; your preferences stay. To remove it, turn off the right-click menu and startup in Settings, close the app and delete the folder. Your converted files stay untouched."),
            ("Something not working?", "<a href=\"https://forms.gle/Mt98GQeuzUczXLnV8\">Tell me in this form</a>. It helps to know which file it was and which button you used.")],
        "hint": "Try it: these are the app's own options for each type of file. Here the work is simulated and nothing is uploaded.",
        "tools_title": "17 things she can do", "tools_lead": "It always saves a new copy. Your original file stays untouched.",
        "groups": [
            ("Convert", [("word", "To Word", "From a PDF or photo to a document you can keep editing, with its lists, tables and index."), ("ppt", "To PowerPoint", "Your photos or the pages of a PDF, one per slide."), ("xls", "To Excel", "Takes just the tables and gives each one its own sheet."), ("pdf", "To PDF", "From Word, PowerPoint, Excel or photos, ready to send."), ("img", "To images", "One image per page, or a new format for your photos."), ("text", "Get text", "It reads photos and scanned documents too.")]),
            ("Organise", [("join", "Join PDFs", "Puts PDFs, photos and Office documents into a single file."), ("desk", "Arrange", "A table with every page, to move, turn or remove them."), ("cut", "Split", "By page, by ranges or in groups."), ("zip", "Compress", "Makes the file light enough for an email.")]),
            ("Get it ready", [("number", "Number", "Choose where the number goes and whether the cover counts."), ("stamp", "Watermark", "DRAFT, your name or anything you want to write."), ("sign", "Sign", "Takes your signature from a photo and places it where you say."), ("lock", "Password", "Add one to a PDF, or remove it if you know it.")]),
            ("Photos and privacy", [("scan", "Scan", "Straightens the photo of a page and removes its shadows."), ("bare", "Remove background", "Cuts out by itself and lets you choose object by object."), ("hide", "Hide data", "Finds names, ID numbers, phones and emails, and truly deletes them.")]),
        ],
        "pick_title": "Choose what stays", "pick_text": "The app recognises each object separately. Tap one to add it to the photo or remove it. These cut-outs were made by its engine.",
        "before_title": "Before and after", "before_text": "Drag the handle. The original photo is on the left and what the app gave back is on the right.",
        "shots_title": "What it looks like", "shots": [("app-en", "The main window, with a PDF already turned into Word and a photo waiting."), ("fondo-en", "Removing a background: the highlighted cookie is added with a click.")],
        "inside": "What happens inside the box", "inside_lead": "The window is HTML, CSS and JavaScript with no frameworks. Python does the heavy lifting.",
        "steps": [
            ("A Word file you can edit", "A PDF only stores where each letter goes. The engine groups letters into paragraphs, lists, tables and an index, and writes the document again. Then it compares both texts and tells you which pages are worth checking."),
            ("Office without owning Office", "A trimmed copy of LibreOffice works in the background, offline, to turn Word, PowerPoint and Excel into PDF."),
            ("Computer vision on your PC", "BiRefNet cuts out the main subject and SAM 2.1 recognises each object. Before starting, the app checks memory and the graphics card; if they aren't enough, it uses ISNet, which is lighter."),
            ("A scanner that understands perspective", "OpenCV finds the four corners of the page, works out its real proportions, straightens it and cleans the shadows. If it gets it wrong, you move the corners by hand."),
            ("Recipes: several steps in one button", "“Hand in lab” joins the files, compresses them and numbers them in one go. You can create your own. Compressing comes before writing on the pages, so the numbers stay sharp."),
            ("Calico on the desktop", "She's a transparent window that takes dragged files and gives them back the same way: grab the finished page and drop it into an email or a folder. She's also in the Windows right-click menu."),
            ("A queue that doesn't freeze", "Conversions run apart from the window. If one file fails, the rest carry on and Calico tells you what happened."),
            ("Tests", "178 automated tests, plus full walkthroughs in the packaged app before each version."),
        ],
        "private_title": "Your files stay with you",
        "private_text": "<p>Convertigato doesn't upload your documents anywhere and works offline. The photo models and text recognition run on your computer too.</p><p>“Hide data” doesn't place a rectangle on top: it removes that part of the file so it can't be copied.</p>",
        "limits_title": "Good to know",
        "limits": ["It's only for 64-bit Windows 10 and 11, and it's heavy because it carries its models inside. Removing backgrounds works best with 8 GB of memory or more.", "The signature is an image. It doesn't replace a certified digital signature.", "From a scanned document it recovers the text, but not always bold type or images.", "A PDF with a very busy layout may need some touch-ups in Word."],
        "photos": f'Sample photos from Wikimedia Commons, under a CC0 licence: <a href="{CAT}">cat</a> and <a href="{COFFEE}">coffee and cookies</a>. The photo of the page is a simulation.',
        "rights": "BiRefNet, SAM 2.1, ISNet, PyMuPDF, LibreOffice and OpenCV belong to their authors. Convertigato is <a href=\"https://github.com/bee-17/convertigato\">open source</a>, under the AGPL-3.0.",
    },
}


def main():
    icons = dict(re.findall(r'<symbol id="t-([a-z]+)" viewBox="0 0 40 40">(.*?)</symbol>', (ROOT / "web/index.html").read_text("utf-8")))
    page = (ROOT / "page/index.html").read_text("utf-8")
    shutil.rmtree(DOCS, ignore_errors=True)
    shutil.copytree(ROOT / "page/img", DOCS / "img")
    shutil.copytree(ROOT / "web/fonts", DOCS / "fonts")
    shutil.copy(ROOT / "web/icon.ico", DOCS)
    shutil.copy(ROOT / "page/demos.js", DOCS)
    (DOCS / "page.css").write_text((ROOT / "page/page.css").read_text("utf-8") + (ROOT / "page/demos.css").read_text("utf-8"), "utf-8", newline="\n")
    for lang, texts in TEXTS.items():
        assert sum(len(tools) for _, tools in texts["groups"]) == len(COLORS)
        ready = {**texts, "lang": lang}
        ready["groups"] = "".join(f'\n    <h3 class="g">{name}</h3><ul class="tools">' + "".join(
            f'<li><svg viewBox="0 0 40 40" aria-hidden="true" style="background:{COLORS[key]}">{icons[key]}</svg><h4>{title}</h4><p>{text}</p></li>' for key, title, text in tools) + "</ul>" for name, tools in texts["groups"])
        ready["steps"] = "".join(f"\n    <div><dt>{name}</dt><dd>{text}</dd></div>" for name, text in texts["steps"])
        ready["down_steps"] = "".join(f"<li><h3>{name}</h3><p>{text}</p></li>" for name, text in texts["down_steps"])
        ready["down_more"] = "".join(f"<details><summary>{name}</summary><p>{text}</p></details>" for name, text in texts["down_more"])
        ready["limits"] = "".join(f"<li>{text}</li>" for text in texts["limits"])
        ready["shots"] = "".join(f'<figure><img src="{texts["root"]}img/{name}.webp" alt="{text}" loading="lazy"><figcaption>{text}</figcaption></figure>' for name, text in texts["shots"])
        folder = DOCS / texts["path"]
        folder.mkdir(exist_ok=True)
        (folder / "index.html").write_text(page.format(**ready), "utf-8", newline="\n")
    (DOCS / ".nojekyll").touch()


if __name__ == "__main__":
    main()
