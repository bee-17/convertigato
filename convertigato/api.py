"""Puente entre la ventana (JavaScript) y la lista."""
import base64
import io
import json
import logging
import os
import subprocess
import threading
from pathlib import Path

import webview
from PIL import Image

from . import cutout, scan, __version__, clip, inbox, privacy, recipes, settings, shell, signature, tasks
from .floating import Floating
from .jobs import Queue
from .notify import notify

ICON = Path(__file__).parents[1] / "web" / "icon.ico"


FILES = f"PDF Office e imágenes ({';'.join('*.' + kind for kind in tasks.ACCEPTS['join'])})"  # pywebview no acepta comas en el nombre

PHOTOS = f"Imágenes ({';'.join('*.' + kind for kind in tasks.IMAGES)})"


def as_url(image, form="PNG"):
    buffer = io.BytesIO()
    image.convert("RGB" if form == "JPEG" else "RGBA").save(buffer, form, **({"quality": 82} if form == "JPEG" else {}))
    return f"data:image/{form.lower()};base64,{base64.b64encode(buffer.getvalue()).decode()}"


class Api:
    def __init__(self):
        self._desk, self._sheets, self._bare, self._objects = [], [], None, None
        self._window = None
        self._settings = settings.load()
        self._queue = Queue(self._on_idle)
        self._closing = threading.Event()
        self._calico = Floating(self)
        self._quit = False
        self._paper = None  # lo que se está revisando para tapar datos
        self._reading = threading.Lock()
        # Por si la app cambió de carpeta.
        if self._settings["menu"]:
            self._try("menu", True)
        if self._settings["startup"]:
            self._try("startup", True)

    def setup(self):
        return {"version": __version__, "settings": self._settings, "accepts": tasks.ACCEPTS, "group": tasks.GROUP}

    def ready(self):
        """La ventana ya puede recibir archivos del clic derecho."""
        inbox.watch(self._receive, self._closing)

    def state(self):
        return self._queue.snapshot()

    # --- la lista ---
    def add_paths(self, paths):
        known = [path for path in paths if tasks.kind(path) in tasks.ACCEPTS["join"]]
        return {"added": len(self._queue.add(known)), "unknown": len(paths) - len(known)}

    def pick_files(self):
        return list(self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True, file_types=(FILES,)) or ())

    def paste(self):
        """Ctrl+V en la ventana: una captura o archivos copiados."""
        from System import Action
        found = []
        self._window.native.Invoke(Action(lambda: found.extend(clip.take(lang=self._settings["lang"]))))
        return found

    def convert(self, task, pages="", more=None, ids=None):
        more = {name: more[name] for name in ("text", "key", "take", "name", "recipe") if name in (more or {})}
        if task == "recipe":
            more["recipe"] = self._recipe(more.get("recipe"))
            if not more["recipe"]:
                return {"started": 0, "skipped": 0}
        if task == "lock":  # poner y quitar no se mezclan
            ids = [job.id for job in self._queue.jobs() if job.status == "waiting" and (ids is None or job.id in ids) and job.locked == bool(more.get("take"))]
        started, skipped = self._start(task, ids, pages, **more)
        return {"started": started, "skipped": skipped}

    def cancel(self, job_id):
        self._queue.cancel(job_id)

    def again(self, job_id):
        self._queue.again(job_id)

    def remove(self, job_id):
        self._queue.remove(job_id)

    def move(self, job_id, by):
        self._queue.move(job_id, by)

    def clear_finished(self):
        self._queue.clear_finished()

    def copy_text(self, job_id):
        """Pone en el portapapeles el texto que se sacó."""
        from System import Action
        from System.Windows.Forms import Clipboard
        job = self._queue.get(job_id)
        if not job or not job.path or not Path(job.path).exists():
            return False
        text = Path(job.path).read_text("utf-8")
        self._window.native.Invoke(Action(lambda: Clipboard.SetText(text)))
        return True

    def sample(self, task, job_id, text="", recipe=None):
        """La vista previa de numerar y de la marca de agua."""
        job = self._queue.get(job_id) if job_id else None
        try:
            image, real = tasks.sample(task, job and job.sources[0], {**self._settings, "text": text, "recipe": recipe and {"number": None, "stamp": None, **recipe}})
        except tasks.Problem:
            return None
        return {"url": as_url(image, "JPEG"), "real": real}

    # --- quitar el fondo ---
    def bare_open(self, job_id):
        """La foto y su recorte, para revisarlo con el pincel."""
        job = self._queue.get(job_id)
        try:
            if not job:
                raise tasks.Problem("missing")
            image = tasks.open_image(job.sources[0])
            image.thumbnail((1400, 1400))
            alpha = cutout.mask(image)
        except tasks.Problem as problem:
            return {"error": str(problem)}
        except cutout.Missing:
            return {"error": "no_model"}
        self._bare, self._objects, self._auto = image, None, alpha
        return {"title": job.title, "photo": as_url(image, "PNG" if "A" in image.mode else "JPEG"), "mask": as_url(self._as_ink(alpha)), "found": alpha.getextrema()[1] >= 60}

    def bare_objects(self):
        """Prepara el reconocer objetos. Tarda poco más de un segundo."""
        image = self._bare
        if not image:
            return False
        try:
            objects = cutout.Objects(image, self._auto)
        except cutout.Missing:
            return False
        if self._bare is image:
            self._objects = objects
        return self._bare is image

    def bare_point(self, x, y, step=0):
        """Qué objeto hay bajo el mouse, para marcarlo."""
        objects = self._objects
        if not objects:
            return None
        level, count, shape = objects.pick(x, y, step)
        if shape is None:
            return None
        return {"url": as_url(self._as_ink(Image.fromarray(shape.astype("uint8") * 255))), "step": level - objects.at(x, y)[1], "count": count}

    def bare_pick(self, x, y, step=0):
        objects = self._objects
        found = objects.cut(x, y, step) if objects else None
        return {"fine": as_url(self._as_ink(found[0])), "wide": as_url(self._as_ink(found[1]))} if found else None

    @staticmethod
    def _as_ink(alpha):
        image = Image.new("RGBA", alpha.size, "white")
        image.putalpha(alpha)
        return image

    def _mask(self, url):
        """El recorte que manda la ventana, como imagen en grises."""
        with Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))) as image:
            return image.convert("RGBA").getchannel("A")

    def bare_look(self, mask, back, frame, shade):
        image = self._bare
        if not image:
            return None
        small, alpha = image.copy(), self._mask(mask)
        small.thumbnail((520, 520))
        made = cutout.compose(small, alpha.resize(small.size, Image.LANCZOS), back, frame, shade)
        made.thumbnail((400, 400))
        return as_url(made)

    def bare_close(self):
        self._bare = self._objects = self._auto = None

    def bare_save(self, job_id, mask, back, frame, shade):
        self.bare_close()
        buffer = io.BytesIO()
        self._mask(mask).save(buffer, "PNG")
        return self._start("bare", [job_id], mask=buffer.getvalue(), back=back, frame=frame, shade=shade)[0]

    # --- el escáner ---
    def scan_open(self, ids):
        found = [job for job in self._queue.jobs() if job.id in ids]
        try:
            for job in found:
                tasks.open_image(job.sources[0]).close()
        except tasks.Problem as problem:
            return {"error": str(problem), "title": job.title}
        self._sheets = [job.sources[0] for job in found]
        return {"names": [job.title for job in found]}

    def _sheet(self, place, most):
        image = tasks.open_image(self._sheets[place]).convert("RGB")
        image.thumbnail((most, most))
        return image

    def scan_photo(self, place, search=True):
        if place >= len(self._sheets):
            return None
        image = self._sheet(place, 1300)
        return {"url": as_url(image, "JPEG"), "corners": scan.corners(image) if search else None}

    def scan_look(self, place, corners, look, turn):
        if place >= len(self._sheets):
            return None
        return as_url(scan.flatten(self._sheet(place, 1300), corners, look, turn, 700), "JPEG")

    def scan_close(self):
        self._sheets = []

    def scan_save(self, ids, sheets):
        self._sheets = []
        return self._start("scan", ids, sheets=sheets)[0]

    # --- las recetas ---
    def _recipe(self, recipe_id):
        return next((recipe for recipe in self._settings["recipes"] if recipe["id"] == recipe_id), None)

    def recipe_save(self, raw):
        """Guarda una nueva o cambia la que ya estaba. Devuelve su id, o None si no sirve."""
        fresh, mine = recipes.clean(raw), self._settings["recipes"]
        old = fresh and self._recipe(fresh["id"])
        if not fresh or not old and len(mine) >= recipes.MOST:
            return None
        if old:
            mine[mine.index(old)] = {**fresh, "uses": old["uses"]}
        else:
            mine.append(fresh)
        self._save()
        return {"id": fresh["id"], "recipes": mine}

    def recipe_remove(self, recipe_id):
        self._settings["recipes"] = [recipe for recipe in self._settings["recipes"] if recipe["id"] != recipe_id]
        self._save()
        return self._settings["recipes"]

    # --- tapar datos ---
    def hide_open(self, job_id):
        job = self._queue.get(job_id)
        try:
            if not job or not job.sources[0].is_file():
                raise tasks.Problem("missing")
            if job.kind == "pdf":
                tasks.open_pdf(job.sources[0]).close()  # avisa si está dañado o tiene contraseña
            else:
                tasks.open_image(job.sources[0]).close()
        except tasks.Problem as problem:
            return {"error": str(problem)}
        self.hide_close()
        with self._reading:
            self._paper = privacy.Paper(job.sources[0], self._settings["lang"])
            return {"count": self._paper.count, "title": job.title}

    def hide_page(self, number):
        with self._reading:
            if not self._paper:
                return None
            buffer = io.BytesIO()
            image = self._paper.image(number)
            image.thumbnail((1400, 2000))
            image.save(buffer, "JPEG", quality=85)
        return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()

    def hide_find(self, terms, kinds):
        with self._reading:
            return self._paper.find([str(term) for term in terms], [name for name in kinds if name in privacy.PATTERNS]) if self._paper else []

    def hide_close(self):
        with self._reading:
            if self._paper:
                self._paper.close()
                self._paper = None

    # --- la mesa de páginas ---
    def desk_open(self, ids):
        found = [job for job in self._queue.jobs() if job.id in ids]
        for job in found:
            try:
                (tasks.open_pdf if job.kind == "pdf" else tasks.open_image)(job.sources[0]).close()
            except tasks.Problem as problem:
                return {"error": str(problem), "title": job.title}
        self.desk_close()
        with self._reading:
            self._desk = [privacy.Paper(job.sources[0], self._settings["lang"]) for job in found]
            return {"files": [{"name": job.title, "count": paper.count} for job, paper in zip(found, self._desk)]}

    def desk_thumb(self, source, page):
        with self._reading:
            if source >= len(self._desk):
                return None
            image = self._desk[source].image(page, 320)
        image.thumbnail((320, 320))
        return as_url(image, "JPEG")

    def desk_close(self):
        with self._reading:
            for paper in self._desk:
                paper.close()
            self._desk = []

    def desk_save(self, ids, pages):
        paths = [str(paper.path) for paper in self._desk]
        self.desk_close()
        return self._start("desk", ids, order=[(paths[source], page, turn) for source, page, turn in pages])[0]

    # --- firmar (la página se ve con hide_open y hide_page) ---
    def sign_kept(self):
        return as_url(Image.open(signature.KEPT)) if signature.KEPT.exists() else None

    def sign_forget(self):
        signature.KEPT.unlink(missing_ok=True)

    def sign_photo(self):
        """Una firma en papel. None: no eligió nada; "": no se distingue un trazo."""
        chosen = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=(PHOTOS,))
        if not chosen:
            return None
        try:
            found = signature.from_photo(tasks.open_image(chosen[0]))
        except tasks.Problem:
            found = None
        return as_url(found) if found else ""

    def sign_save(self, job_id, picture, marks, keep):
        self.hide_close()
        png = base64.b64decode(picture.split(",", 1)[1])
        if keep:
            signature.KEPT.parent.mkdir(parents=True, exist_ok=True)
            signature.KEPT.write_bytes(png)
        return self._start("sign", [job_id], signature=png, marks=marks)[0]

    def hide_save(self, job_id, spots):
        self.hide_close()
        return self._start("hide", [job_id], spots=spots)[0]

    def open(self, job_id):
        return self._open(job_id, self._launch)

    def show(self, job_id):
        return self._open(job_id, self._reveal)

    # --- preferencias ---
    def set_option(self, name, value):
        if value not in settings.CHOICES.get(name, ()):
            return False
        if name in ("menu", "startup") and not self._try(name, value):
            return False
        self._settings[name] = value
        if name == "lang" and self._settings["menu"]:
            self._try("menu", True)
        if name == "floating":
            self._calico.toggle(value)
        self._save()
        return True

    def open_help(self):
        os.startfile("https://forms.gle/2DyTzfV9kDDiGjCM6")

    def open_source(self):
        os.startfile("https://github.com/bee-17/convertigato")

    def choose_folder(self):
        chosen = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        if chosen:
            self._settings.update(folder=str(chosen[0]), where="folder")
            self._save()
        return self._settings

    def open_folder(self):
        folder = Path(self._settings["folder"])
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)

    # --- por dentro ---
    def _start(self, task, ids, pages="", **more):
        if task not in tasks.ACCEPTS:
            return 0, 0
        options = {name: self._settings[name] for name in ("image", "dpi", "zip", "lang", "place", "count", "cover", "look", "strength", "back", "frame", "shade", "scan")}
        kinds = {tasks.group(job.kind) for job in self._queue.jobs() if job.status == "waiting" and (ids is None or job.id in ids) and job.kind in tasks.ACCEPTS[task]}
        started = self._queue.start(task, self._folder_for, {**options, **more, "pages": pages}, ids)
        if task == "recipe" and started[0]:
            more["recipe"]["uses"] += 1
            self._save()
            return started
        for kind in kinds:
            counts = self._settings["used"].setdefault(kind, {})
            counts[task] = counts.get(task, 0) + 1
        if kinds:
            self._save()
        return started

    def _folder_for(self, source):
        return source.parent if self._settings["where"] == "beside" and source.parent != clip.SHOTS else self._settings["folder"]

    def _save(self):
        settings.save(self._settings)

    def _try(self, name, wanted):
        try:
            if name == "startup":
                shell.startup(wanted)
            elif wanted:
                shell.install(self._settings, ICON)
            else:
                shell.remove()
            return True
        except OSError as error:
            logging.warning("No se pudo cambiar %s en Windows: %s", name, error)
            return False

    def _receive(self, task, paths, recipe_id=None):
        """Llega algo desde el Explorador. Unir y dividir esperan: ahí falta elegir."""
        ids = self._queue.add([path for path in paths if tasks.kind(path) in tasks.ACCEPTS["join"]])
        ready = ids and task in ("word", "img", "zip", "pdf", "text", "ppt", "xls")
        if task == "bare" and len(ids) > 1:  # una sola se revisa en la ventana
            ready = True
        recipe = self._recipe(recipe_id) if task == "recipe" else None
        if recipe and ids and not recipe["lock"]:  # la contraseña se escribe en la ventana
            ready = True
        if ready:
            self._start(task, ids, **({"recipe": recipe} if recipe else {}))
        if not (ready and self._calico.visible and not self._window.native.Visible):  # si está sola, trabaja sin abrir la ventana
            self._front()
        self._window.run_js(f"arrived({json.dumps(task)}, {json.dumps(ids)}, {json.dumps(recipe_id)})")

    def _front(self):
        from System import Action
        form = self._window.native

        def show():
            form.Show()
            if form.WindowState.ToString() == "Minimized":
                self._window.restore()
            form.Activate()
        form.BeginInvoke(Action(show))

    def _open(self, job_id, action):
        job = self._queue.get(job_id)
        if not job or not job.path or not Path(job.path).exists():
            return False
        return action(job.path) or True

    def _reveal(self, path):
        subprocess.Popen(f'explorer /select,"{path}"')

    def _launch(self, path):
        """Lo abre; si la PC no tiene con qué (por ejemplo, sin Word), muestra dónde está."""
        if shell.has_program(path):
            os.startfile(path)
            return None
        self._reveal(path)
        return "no_program"

    def _on_idle(self, batch):
        done = [job for job in batch if job.status == "done"]
        failed = sum(job.status == "error" for job in batch)
        if self._settings["open"] and len(done) == 1:
            if self._launch(done[0].path):
                self._window.run_js("noProgram()")
        if not self._settings["notify"] or not done and not failed:
            return
        if self._settings["lang"] == "es":
            title, text = "Calicó terminó", f"Listos: {len(done)}" + (f". Con error: {failed}" if failed else "")
        else:
            title, text = "Calico is done", f"Finished: {len(done)}" + (f". Failed: {failed}" if failed else "")
        notify(self._window, settings.named(title, self._settings), text, self._front)

    def _on_drop(self, event):
        paths = [file.get("pywebviewFullPath") for file in event.get("dataTransfer", {}).get("files", [])]
        self._window.run_js(f"addPaths({json.dumps([path for path in paths if path])})")

    def _float(self):
        if self._settings["floating"]:
            self._calico.toggle(True)

    def _on_closing(self):
        """Con Calicó en el escritorio, cerrar la ventana solo la guarda."""
        if self._calico.visible and not self._quit:
            self._window.hide()
            return False

    def _exit(self):
        self._quit = True
        self._window.destroy()

    def _close(self):
        self._closing.set()
        self._queue.close()
