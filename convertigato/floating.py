"""Calicó en el escritorio: una ventanita transparente que recibe archivos.

Vive en el hilo de la ventana principal. Los cuadros ya vienen dibujados (tools/make_calico.py),
así que solo cambia de imagen y casi no gasta."""
import ctypes
import json
import logging
import os
import threading
import time
from pathlib import Path

from . import clip, office, settings, tasks
from .bubble import Bubble, Item
from .layer import Layer, pixels, user32

WEB = Path(__file__).parents[1] / "web"
SIDE = 176  # tamaño en pantalla, antes de la escala de Windows
SPEED = {"hello": 16, "idle": 12, "sleep": 6, "over": 14, "busy": 16, "done": 14, "oops": 10, "love": 12}  # cuadros por segundo
NAP, PROUD, LOVE = 90, 25, 2.2  # segundos hasta dormirse, mostrando el resultado y ronroneando
PAPER = (.03, .36, .30, .68)  # dónde está cada cosa en el dibujo: izquierda, arriba, derecha, abajo
HEAD = (.28, .18, .72, .62)
TEXTS = {
    "es": {"what": "¿Qué hacemos con {}?", "files": "estos {} archivos", "word": "A Word", "img": "A imágenes", "pdf": "A PDF",
           "join": "Unir PDF", "cut": "Dividir", "zip": "Comprimir", "text": "Sacar texto", "hide": "Tapar datos", "desk": "Ordenar hojas", "number": "Numerar", "stamp": "Marca de agua", "lock": "Contraseña", "unlock": "Quitar contraseña", "recipe": "Receta", "scan": "Escanear", "bare": "Quitar fondo", "sign": "Firmar", "ppt": "A PowerPoint", "xls": "A Excel", "homeless": "No hay con qué abrirlo", "drive": "Abrir Google Drive", "sure": "Tu archivo está bien. Arrástralo a Google Drive y ahí lo abres y editas.", "unknown": "Mmm, ese no lo conozco", "known": "Entiendo PDF, Word, PowerPoint, Excel y fotos.",
           "hello": "¡Hola! ¿Me das trabajo?", "drop": "Suéltame encima un PDF, Word, PowerPoint, Excel o fotos.", "ready": "¡Listo!", "take": "Llévatelo arrastrando", "image": "Usar tu captura", "copied": "Usar lo que copiaste", "often": "lo que más usas", "open": "Abrir", "failed": "Algo no salió bien",
           "see": "Ver qué pasó", "busy": "Estoy en eso…", "cancel": "Cancelar", "pick": "Elegir archivos", "app": "Abrir Convertigato",
           "rest": "Que Calicó descanse", "exit": "Cerrar todo",
           "why": {"word": "para editarlo", "text": "para copiarlo", "pdf": "listo para enviar", "img": "una por página", "zip": "que pese menos", "cut": "por páginas", "join": "todo en uno", "hide": "nombres, DNI…", "desk": "girar, quitar…", "number": "1, 2, 3…", "stamp": "BORRADOR…", "lock": "que nadie lo abra", "unlock": "si te la sabes", "recipe": "varios pasos", "scan": "derecha y sin sombras", "bare": "solo el objeto", "sign": "con tu firma", "ppt": "una por página", "xls": "solo las tablas"}},
    "en": {"what": "What should we do with {}?", "files": "these {} files", "word": "To Word", "img": "To images", "pdf": "To PDF",
           "join": "Join PDFs", "cut": "Split", "zip": "Compress", "text": "Get text", "hide": "Hide data", "desk": "Arrange", "number": "Number", "stamp": "Watermark", "lock": "Password", "unlock": "Remove password", "recipe": "Recipe", "scan": "Scan", "bare": "No background", "sign": "Sign", "ppt": "To PowerPoint", "xls": "To Excel", "homeless": "No program can open it", "drive": "Open Google Drive", "sure": "Your file is fine. Drag it to Google Drive to open and edit it there.", "unknown": "Hmm, I don't know that one", "known": "I understand PDF, Word, PowerPoint, Excel and photos.",
           "hello": "Hi! Any work for me?", "drop": "Drop a PDF, Word, PowerPoint, Excel or photos on me.", "ready": "All done!", "take": "Drag it anywhere", "image": "Use your screenshot", "copied": "Use what you copied", "often": "your usual", "open": "Open", "failed": "Something went wrong",
           "see": "See what happened", "busy": "I'm on it…", "cancel": "Cancel", "pick": "Choose files", "app": "Open Convertigato",
           "rest": "Let Calico rest", "exit": "Close everything",
           "why": {"word": "to edit it", "text": "to copy it", "pdf": "ready to send", "img": "one per page", "zip": "smaller file", "cut": "by pages", "join": "all in one", "hide": "names, IDs…", "desk": "turn, remove…", "number": "1, 2, 3…", "stamp": "DRAFT…", "lock": "keep it private", "unlock": "if you know it", "recipe": "several steps", "scan": "straight, no shadows", "bare": "just the object", "sign": "with your signature", "ppt": "one per page", "xls": "just the tables"}},
}


def choices(kinds):
    """Qué se puede hacer con esos archivos, en el orden del menú."""
    names = [name for name in ("word", "text", "pdf", "scan", "bare", "ppt", "xls", "img", "zip", "cut", "join", "desk", "number", "stamp", "sign", "lock", "hide") if kinds and all(kind in tasks.ACCEPTS[name] for kind in kinds)]
    if len(kinds) < 2 and "join" in names:
        names.remove("join")
    if len(kinds) > 1:  # estas piden mirar cada archivo
        names = [name for name in names if name not in ("cut", "sign", "hide")]
    if "pdf" in names and "join" in names and all(kind in tasks.IMAGES for kind in kinds):  # es lo mismo
        names.remove("join")
    if any(kind in office.KINDS for kind in kinds):  # con Word, PowerPoint o Excel, casi siempre se busca el PDF
        names.sort(key=("pdf", "join", "img", "text", "xls", "number", "stamp", "lock").index)
    return names


def favorite(kinds, used):
    """Lo que casi siempre se hace con ese tipo de archivo, si ya está claro."""
    groups = {tasks.group(kind) for kind in kinds}
    counts = sorted(used.get(groups.pop(), {}).items(), key=lambda pair: -pair[1]) if len(groups) == 1 else []
    if counts and counts[0][1] >= 3 and (len(counts) == 1 or counts[0][1] > counts[1][1]):
        return counts[0][0]
    return None


def mood(jobs, seen, now):
    """Qué hace Calicó: (estado, avance, último trabajo terminado). `seen` recuerda cuándo acabó cada uno."""
    alive = {job.id for job in jobs}
    for key in [key for key in seen if key not in alive]:
        del seen[key]
    for job in jobs:
        if job.status in ("done", "error"):
            seen.setdefault(job.id, now)
        else:
            seen.pop(job.id, None)
    working = [job for job in jobs if job.status in ("queued", "working")]
    if working:
        return "busy", max(job.progress for job in working), None
    last = max((job for job in jobs if job.id in seen), key=lambda job: seen[job.id], default=None)
    if last and now - seen[last.id] < PROUD:
        return ("done" if last.status == "done" else "oops"), 0, last
    return "idle", 0, last


def load_frames(side):
    """Los cuadros a la medida de la pantalla, en el formato que pide Windows."""
    from PIL import Image

    info = json.loads((WEB / "calico.json").read_text("utf-8"))
    size, columns, frames = info["size"], info["columns"], {}
    with Image.open(WEB / "calico.webp") as sheet:
        sheet = sheet.convert("RGBA")
    for state, (start, count) in info["states"].items():
        frames[state] = []
        for n in range(start, start + count):
            x, y = n % columns * size, n // columns * size
            frames[state].append(pixels(sheet.crop((x, y, x + size, y + size)), (side, side)))
    return frames


class Floating:
    def __init__(self, api):
        self._api, self._form, self.visible = api, None, False
        self._seen, self._last, self._bubble, self._ask = {}, None, None, False
        self._state, self._since, self._active = "hello", 0, 0
        self._down = self._moved = None
        self._over = self._giving = False
        self._given, self._strokes, self._loved = set(), [], 0

    def toggle(self, wanted):
        """Se puede llamar desde cualquier hilo."""
        from System import Action
        self._api._window.native.BeginInvoke(Action(self._show if wanted else self._hide))

    # --- la ventanita ---
    def _show(self):
        if self.visible:
            return
        try:
            if self._form is None:
                self._build()
            self._enter("hello")
            self._active = time.monotonic()
            self._form.Show()
            self._draw()
            self._timer.Start()
            self.visible = True
        except Exception:
            logging.exception("Calicó no pudo salir al escritorio")

    def _hide(self):
        if self.visible:
            self.visible = False
            self._timer.Stop()
            self._form.Hide()
            self._bubble.close()

    def _build(self):
        import System.Windows.Forms as forms
        from System.Drawing import Point, Size

        self._forms = forms
        scale = user32.GetDpiForSystem() / 96
        self._side = round(SIDE * scale)
        self._layer = Layer("Calicó")
        form = self._form = self._layer.form
        form.Size = Size(self._side, self._side)
        form.Location = self._place(self._api._settings["spot"])
        self._frames = {state: [self._layer.bitmap(self._side, self._side, data) for data in group] for state, group in load_frames(self._side).items()}
        self._bubble = Bubble(scale, self._answered)
        form.AllowDrop = True
        form.DragEnter += self._drag_enter
        form.DragLeave += self._drag_leave
        form.DragDrop += self._drop
        form.MouseDown += self._mouse_down
        form.MouseMove += self._mouse_move
        form.MouseUp += self._mouse_up
        form.FormClosing += self._form_closing
        self._point = Point
        self._timer = forms.Timer()
        self._timer.Interval = 30
        self._timer.Tick += self._tick
        self._drawn, self._fullscreen_check = None, 0

    def _place(self, spot):
        """Donde la dejó, si esa pantalla sigue ahí; si no, abajo a la derecha."""
        from System.Drawing import Point, Rectangle
        if spot:
            half = Rectangle(spot[0] + self._side // 4, spot[1] + self._side // 4, self._side // 2, self._side // 2)
            if any(screen.WorkingArea.Contains(half) for screen in self._forms.Screen.AllScreens):
                return Point(*spot)
        area = self._forms.Screen.PrimaryScreen.WorkingArea
        return Point(area.Right - self._side - self._side // 8, area.Bottom - self._side)

    def _form_closing(self, sender, event):
        if event.CloseReason == self._forms.CloseReason.UserClosing:  # Alt+F4 sobre Calicó
            event.Cancel = True

    # --- la animación ---
    def _enter(self, state):
        if state != self._state:
            self._state, self._since = state, time.monotonic()
        elif state == "hello":
            self._since = time.monotonic()

    def _tick(self, sender, event):
        try:
            self._step()
        except Exception:
            logging.exception("Calicó se tropezó")
            self._timer.Stop()

    def _step(self):
        now = time.monotonic()
        if now - self._fullscreen_check > 1:
            self._fullscreen_check = now
            state = ctypes.c_int()
            ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
            hidden = state.value in (2, 3, 4)  # película, juego o presentación en pantalla completa
            if self._form.Visible == hidden:
                self._form.Visible = not hidden
                self._drawn = None
        if self._bubble.visible:
            self._active = now
            self._bubble.watch()
        doing, progress, self._last = mood(self._api._queue.jobs(), self._seen, now)
        if doing == "done" and (self._giving or self._last.id in self._given):  # el papelito ya no está en sus patitas
            doing = "idle"
        if self._state == "hello" and now - self._since < 1.1:
            pass
        elif self._over or self._ask:
            self._enter("over")
            self._active = now
        elif doing != "idle":
            self._enter(doing)
            self._active = now
        elif now < self._loved:
            self._enter("love")
            self._active = now
        elif now - self._active > NAP:
            self._enter("sleep")
        else:
            self._enter("idle")
        self._draw(progress)

    def _draw(self, progress=0):
        name = f"busy{min(5, int(progress * 5.99))}" if self._state == "busy" else self._state
        frame = int((time.monotonic() - self._since) * SPEED[self._state])
        group = self._frames[name]
        frame = min(frame, len(group) - 1) if self._state == "hello" else frame % len(group)
        if (name, frame) == self._drawn or not self._form.Visible:
            return
        self._drawn = name, frame
        self._layer.paint(group[frame], self._side, self._side)

    # --- el mouse ---
    def _mouse_down(self, sender, event):
        self._active = time.monotonic()
        if event.Button == self._forms.MouseButtons.Left:
            self._down, self._moved = (event.X, event.Y), False
            self._paper = self._holds_paper(event)

    def _mouse_move(self, sender, event):
        if self._down is None:
            self._form.Cursor = self._forms.Cursors.Hand if self._holds_paper(event) else self._forms.Cursors.Default
            self._pet(event.X / self._side, event.Y / self._side)
            return
        by = event.X - self._down[0], event.Y - self._down[1]
        if self._paper and max(map(abs, by)) > 5:
            self._down = None
            self._give(self._last)
        elif self._moved or max(map(abs, by)) > 5:
            self._bubble.close()
            self._moved = True
            self._form.Location = self._point(self._form.Left + by[0], self._form.Top + by[1])

    def _mouse_up(self, sender, event):
        pressed, self._down = self._down, None
        if pressed is None:  # fue un papelito que ya entregó
            return
        if self._moved:
            self._form.Location = self._place([self._form.Left, self._form.Top])
            self._api._settings["spot"] = [self._form.Left, self._form.Top]
            self._api._save()
        else:
            self._own_menu()

    def _holds_paper(self, event):
        x, y = event.X / self._side, event.Y / self._side
        return self._state == "done" and self._last is not None and PAPER[0] <= x <= PAPER[2] and PAPER[1] <= y <= PAPER[3]

    def _pet(self, x, y):
        """Pasarle el mouse por la cabecita de un lado a otro la hace ronronear."""
        now = time.monotonic()
        if not (HEAD[0] <= x <= HEAD[2] and HEAD[1] <= y <= HEAD[3]):
            return
        if self._strokes and now - self._strokes[-1][0] > .5:
            self._strokes = []
        self._strokes = [stroke for stroke in self._strokes if now - stroke[0] < 1.6] + [(now, x)]
        places = [x for _, x in self._strokes]
        steps = [after - before for before, after in zip(places, places[1:]) if abs(after - before) > .004]
        turns = sum(before * after < 0 for before, after in zip(steps, steps[1:]))
        if turns >= 2 and sum(map(abs, steps)) > .7 or turns and now < self._loved:
            self._loved = now + LOVE

    def _give(self, job):
        """Entrega el archivo: se suelta en una carpeta, un correo o una página."""
        if not job or not job.path or not Path(job.path).exists():
            return
        from System import Array, String
        data = self._forms.DataObject(self._forms.DataFormats.FileDrop, Array[String]([str(job.path)]))
        self._giving = True
        try:
            if self._form.DoDragDrop(data, self._forms.DragDropEffects.Copy) != getattr(self._forms.DragDropEffects, "None"):
                self._given.add(job.id)
        finally:
            self._giving = False

    # --- archivos ---
    def _drag_enter(self, sender, event):
        files = not self._giving and event.Data.GetDataPresent(self._forms.DataFormats.FileDrop)
        event.Effect = self._forms.DragDropEffects.Copy if files else getattr(self._forms.DragDropEffects, "None")
        self._over = bool(files)

    def _drag_leave(self, sender, event):
        self._over = False

    def _drop(self, sender, event):
        self._over = False
        paths = [str(path) for path in event.Data.GetData(self._forms.DataFormats.FileDrop) or ()]
        if paths:
            from System import Action
            self._form.BeginInvoke(Action(lambda: self._ask_menu(paths)))  # deja libre al Explorador

    def _ask_menu(self, paths):
        t = TEXTS[self._api._settings["lang"]]
        good = [path for path in paths if tasks.kind(path) in tasks.ACCEPTS["join"] and Path(path).is_file()]
        if not good:
            self._say(t["unknown"], [], t["known"])
            return
        name = Path(good[0]).name if len(good) == 1 else t["files"].format(len(good))
        if any(tasks.locked(path) for path in good):  # antes de nada hay que quitarla
            self._say(t["what"].format(name), [Item("tile", "lock", t["unlock"], lambda: self._work("lock", good), note=t["why"]["unlock"], wide=True)])
            self._ask = True
            return
        kinds = [tasks.kind(path) for path in good]
        names = choices(kinds)
        usual = favorite(kinds, self._api._settings["used"])
        if usual in names:
            names.remove(usual)
            names.insert(0, usual)
        self._say(t["what"].format(name), [Item("tile", task, t[task], lambda task=task: self._work(task, good), note=t["often"] if task == usual else t["why"][task], wide=task == usual) for task in names] + self._recipes(good))
        self._ask = True

    def _recipes(self, paths):
        """Las dos recetas que más usa, a un clic."""
        ready = sorted(self._api._settings["recipes"], key=lambda recipe: -recipe["uses"])[:2]
        return [Item("row", "recipe", recipe["name"], lambda recipe=recipe: self._work("recipe", paths, recipe["id"])) for recipe in ready]

    def _answered(self):
        self._ask = False

    def _work(self, task, paths, recipe=None):
        threading.Thread(target=self._api._receive, args=(task, paths, recipe), daemon=True).start()

    def _own_menu(self):
        if self._bubble.visible:
            self._bubble.close()
            return
        t, api, last = TEXTS[self._api._settings["lang"]], self._api, self._last
        title, note, items = t["hello"], t["drop"], []
        working = next((job for job in api._queue.jobs() if job.status == "working"), None)
        if working:
            title, note = t["busy"], working.title
            items = [Item("row", "x", t["cancel"], lambda: api.cancel(working.id))]
        elif last and last.status == "done":
            title, note = t["ready"], Path(last.path).name
            items = [Item("main", "open", t["open"], lambda: self._open(last)), Item("icon", "show", "", lambda: api.show(last.id)),
                     Item("row", "up", t["take"], None, drag=lambda: self._give(last))]
        elif last:
            title, note, items = t["failed"], last.title, [Item("main", "app", t["see"], api._front)]
        copied = clip.waiting()
        if copied:
            items.append(Item("row", "copy", t["image" if copied == "image" else "copied"], self._paste))
        items += [Item("row", "files", t["pick"], self._pick), Item("row", "app", t["app"], api._front),
                  Item("row", "moon", settings.named(t["rest"], api._settings), self._rest), Item("row", "power", t["exit"], api._exit)]
        self._say(title, items, note)

    def _open(self, job):
        if self._api.open(job.id) == "no_program":
            t = TEXTS[self._api._settings["lang"]]
            self._say(t["homeless"], [Item("row", "up", t["take"], None, drag=lambda: self._give(job)),
                                  Item("row", "open", t["drive"], lambda: os.startfile("https://drive.google.com/drive/my-drive"))], t["sure"])

    def _paste(self):
        self._ask_menu(clip.take(lang=self._api._settings["lang"]))

    def _pick(self):
        dialog = self._forms.OpenFileDialog()
        dialog.Multiselect = True
        dialog.Filter = "PDF, Word, PowerPoint, Excel, JPG, PNG, WebP|" + ";".join("*." + kind for kind in tasks.ACCEPTS["join"])
        if dialog.ShowDialog(self._form) == self._forms.DialogResult.OK:
            self._ask_menu([str(path) for path in dialog.FileNames])

    def _rest(self):
        """Se va del escritorio. La ventana vuelve para que la app no quede escondida."""
        self._hide()
        self._api._settings["floating"] = False
        self._api._save()
        self._api._front()
        threading.Thread(target=self._api._window.run_js, args=("floated(false)",), daemon=True).start()

    def _say(self, title, items, note=""):
        self._bubble.show(title, items, self._form.Bounds, self._api._settings["theme"], note)
