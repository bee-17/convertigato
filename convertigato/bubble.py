"""El globito con el que Calicó pregunta y ofrece sus opciones."""
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path

from .layer import Layer, free, pixels, user32

WEB = Path(__file__).parents[1] / "web"
COLORS = {"bare": "#b0478f", "scan": "#7b6a1e", "recipe": "#b8862b", "number": "#4a7a2e", "stamp": "#2b7fa8", "lock": "#6b4a94", "desk": "#5a63b5", "sign": "#8a5a2b", "ppt": "#c9502c", "xls": "#1d7d4f", "word": "#3b74c4", "img": "#8a63b8", "pdf": "#d9534a", "join": "#1f8577", "cut": "#c2621b", "zip": "#c2456f", "text": "#2f7f9e", "hide": "#4d5663"}
LIGHT = {"paper": "#fffdf7", "field": "#eef7f2", "line": "#cfe4d9", "ink": "#1f3b35", "soft": "#48685f", "action": "#b04c17", "on": "#ffffff", "warm": "#ffe9d2"}
DARK = {"paper": "#1f3d33", "field": "#294c40", "line": "#3b6354", "ink": "#eaf6ef", "soft": "#a9cbbd", "action": "#ffa763", "on": "#2b1406", "warm": "#4a4433"}
WIDTH, PAD, SHADOW, TAIL, FINE = 340, 16, 18, 13, 3  # FINE: se dibuja más grande y se reduce, para bordes suaves


@dataclass
class Item:
    look: str  # tile, row, main, icon
    icon: str
    text: str
    action: object
    box: tuple = None
    note: str = ""  # para qué sirve, en letra chica
    wide: bool = False  # ocupa toda la fila
    drag: object = None  # qué hacer si se arrastra en vez de hacer clic


def is_dark(theme):
    if theme != "auto":
        return theme == "dark"
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def arrange(items, top):
    """Pone cada opción en su sitio y devuelve dónde termina."""
    left, right, y = PAD, WIDTH - PAD, top
    for item in items:
        if item.look == "tile" and item.wide:
            item.box = (left, y, right, y + 98)
            y += 106
    tiles = [item for item in items if item.look == "tile" and not item.wide]
    tall = 75 if len(tiles) > 8 else 82 if len(tiles) > 6 else 98  # si son muchas, van sin la letra chica
    columns = 3 if len(tiles) > 8 else 2
    for start in range(0, len(tiles), columns):
        row = tiles[start:start + columns]
        width = (right - left + 8) / len(row) - 8  # la última fila se estira
        for number, item in enumerate(row):
            x = left + number * (width + 8)
            item.box = (x, y, x + width, y + tall)
        y += tall + 8
    if any(item.look == "tile" for item in items):
        y -= 2
    main = [item for item in items if item.look in ("main", "icon")]
    if main:
        icons = sum(item.look == "icon" for item in main)
        x = left
        for item in main:
            width = 42 if item.look == "icon" else right - left - icons * 50
            item.box = (x, y, x + width, y + 42)
            x += width + 8
        y += 52
    for item in items:
        if item.look == "row":
            item.box = (left - 6, y, right + 6, y + 40)
            y += 42
    return y


class Painter:
    def __init__(self, scale):
        from PIL import Image, ImageFont
        self.scale, self._fonts, self._truetype = scale, {}, ImageFont.truetype
        info = json.loads((WEB / "icons.json").read_text("utf-8"))
        with Image.open(WEB / "icons.webp") as sheet:
            masks = sheet.convert("RGBA").getchannel("A")
        size = info["size"]
        self._icons = {name: masks.crop((n * size, 0, n * size + size, size)) for n, name in enumerate(info["names"])}

    def font(self, size, weight):
        key = size, weight
        if key not in self._fonts:
            font = self._truetype(str(WEB / "fonts" / "Fredoka.ttf"), round(size * self.scale))
            font.set_variation_by_axes([weight if axis["maximum"] > 200 else 100 for axis in font.get_variation_axes()])
            self._fonts[key] = font
        return self._fonts[key]

    def fit(self, text, font, width):
        if font.getlength(text) <= width * self.scale:
            return text
        tail = text[-9:]
        head = text[:-9]
        while head and font.getlength(head + "…" + tail) > width * self.scale:
            head = head[:-1]
        return head + "…" + tail

    def wrap(self, text, font, width):
        lines = [""]
        for word in text.split(" "):
            word = self.fit(word, font, width)
            longer = f"{lines[-1]} {word}".strip()
            if font.getlength(longer) <= width * self.scale:
                lines[-1] = longer
            else:
                lines.append(word)
        return [line for line in lines if line]

    def draw(self, title, note, items, hot, tail, up, dark):
        """Dibuja el globito. `tail`: dónde apunta la puntita; `up`: si va hacia arriba."""
        from PIL import Image, ImageDraw, ImageFilter
        c, s, fine = DARK if dark else LIGHT, self.scale, FINE
        head, small = self.font(17, 600), self.font(13.5, 400)
        lines = self.wrap(title, head, WIDTH - 2 * PAD - 26)
        notes = self.wrap(note, small, WIDTH - 2 * PAD) if note else []
        top = PAD - 2 + len(lines) * 22 + len(notes) * 18 + (4 if notes else 0) + (10 if items else 0)
        body = arrange(items, top) + (PAD - 8 if items else PAD - 2)
        width, height = WIDTH + 2 * SHADOW, body + 2 * SHADOW + TAIL
        x0, y0 = SHADOW, SHADOW + (TAIL if up else 0)
        real = round(width * s), round(height * s)
        shape = Image.new("L", (real[0] * fine, real[1] * fine))
        pen = ImageDraw.Draw(shape)
        k = s * fine
        box = lambda b: tuple(v * k for v in (b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0))
        pen.rounded_rectangle(box((0, 0, WIDTH, body)), 22 * k, fill=255)
        t = max(34, min(WIDTH - 34, tail or 0)) + x0
        base, tip = (y0 + 1, y0 - TAIL) if up else (y0 + body - 1, y0 + body + TAIL)
        if tail is not None:
            pen.polygon([(t * k - 13 * k, base * k), (t * k + 13 * k, base * k), (t * k + 3 * k, (tip - (-3 if up else 3)) * k), (t * k - 3 * k, (tip - (-3 if up else 3)) * k)], fill=255)
            pen.ellipse(((t - 3.4) * k, (tip - (0 if up else 6.8)) * k, (t + 3.4) * k, (tip + (6.8 if up else 0)) * k), fill=255)
        shape = shape.resize(real, Image.LANCZOS)
        image = Image.new("RGBA", real, (15, 40, 32, 0))
        shadow = Image.new("L", real)
        shadow.paste(shape, (0, round(5 * s)))
        image.putalpha(shadow.filter(ImageFilter.GaussianBlur(7 * s)).point(lambda v: v * 80 // 255))
        image.alpha_composite(self._flat(real, c["paper"], shape))

        under = Image.new("RGBA", (real[0] * fine, real[1] * fine))
        pen = ImageDraw.Draw(under)
        for n, item in enumerate(items):
            on = n == hot
            if item.look == "tile":
                color = COLORS[item.icon]
                x = (item.box[0] + item.box[2]) / 2
                pen.rounded_rectangle(box(item.box), 15 * k, fill=mix(color, c["paper"], .2 if on else .1) if on or item.wide else c["field"], outline=color if on or item.wide else c["line"], width=round(2 * k))
                y = item.box[1] + (9 if not on else 7)
                pen.rounded_rectangle(box((x - 20, y, x + 20, y + 40)), 13 * k, fill=color)
            elif item.look == "main":
                pen.rounded_rectangle(box(item.box), 14 * k, fill=mix(c["action"], c["ink"], .82) if on else c["action"])
            elif item.look == "icon":
                pen.rounded_rectangle(box(item.box), 14 * k, fill=c["line"] if on else c["field"], outline=c["line"], width=round(2 * k))
            elif item.look == "close":
                pen.ellipse(box(item.box), fill=c["line"] if on else c["field"])
            else:
                if on:
                    pen.rounded_rectangle(box(item.box), 13 * k, fill=c["field"])
                x, y = item.box[0] + 7, item.box[1] + 5
                pen.rounded_rectangle(box((x, y, x + 30, y + 30)), 10 * k, fill=c["warm"])
        image.alpha_composite(under.resize(real, Image.LANCZOS))

        write = ImageDraw.Draw(image)
        at = lambda x, y: (round((x + x0) * s), round((y + y0) * s))
        y = PAD + 9
        for line in lines:
            write.text(at(PAD, y), line, c["ink"], head, anchor="lm")
            y += 22
        for line in notes:
            write.text(at(PAD, y + 1), line, c["soft"], small, anchor="lm")
            y += 18
        for n, item in enumerate(items):
            left, upper, right, lower = item.box
            middle = (upper + lower) / 2
            if item.look == "tile":
                self._icon(image, item.icon, at((left + right) / 2 - 15, upper + (14 if n != hot else 12)), 30, "#ffffff")
                write.text(at((left + right) / 2, upper + 63), item.text, c["ink"], self.font(14.5 if right - left > 110 else 12.8, 500), anchor="mm")
                if lower - upper > 90:
                    write.text(at((left + right) / 2, upper + 81), item.note, c["soft"], self.font(12, 400), anchor="mm")
            elif item.look == "main":
                font = self.font(16.5, 600)
                span = font.getlength(item.text) / s + 27
                self._icon(image, item.icon, at((left + right - span) / 2, middle - 10), 20, c["on"])
                write.text(at((left + right - span) / 2 + 27, middle), item.text, c["on"], font, anchor="lm")
            elif item.look in ("icon", "close"):
                size = 20 if item.look == "icon" else 14
                self._icon(image, item.icon, at((left + right - size) / 2, middle - size / 2), size, c["ink"])
            else:
                self._icon(image, item.icon, at(left + 13, middle - 9), 18, c["action"])
                write.text(at(left + 48, middle), item.text, c["ink"], self.font(15.5, 500), anchor="lm")
        return image

    def _flat(self, size, color, mask):
        from PIL import Image
        flat = Image.new("RGBA", size, color)
        flat.putalpha(mask)
        return flat

    def _icon(self, image, name, spot, size, color):
        from PIL import Image
        side = round(size * self.scale)
        image.alpha_composite(self._flat((side, side), color, self._icons[name].resize((side, side), Image.LANCZOS)), spot)


def mix(color, other, part):
    a, b = (tuple(int(text[n:n + 2], 16) for n in (1, 3, 5)) for text in (color, other))
    return tuple(round(x * part + y * (1 - part)) for x, y in zip(a, b))


class Bubble:
    """La ventana del globito. Todo ocurre en el hilo de la ventana principal."""

    def __init__(self, scale, closed):
        import System.Windows.Forms as forms
        self._forms, self._scale, self._closed = forms, scale, closed
        self._layer = Layer("Calicó pregunta")
        self._painter, self.items, self.visible = Painter(scale), [], False
        self._cache, self._held, self._pressed = {}, False, None
        form = self._layer.form
        form.MouseDown += self._press
        form.MouseMove += self._move
        form.MouseLeave += lambda sender, event: self._point_at(None)
        form.MouseUp += lambda sender, event: self.pick(self._under(event.X, event.Y))
        form.KeyDown += self._key
        self._timer = forms.Timer()
        self._timer.Interval = 15
        self._timer.Tick += self._rise

    def show(self, title, items, owner, theme, note=""):
        """`owner`: el rectángulo de Calicó en la pantalla."""
        self._timer.Stop()
        self._clean()
        self.items = [Item("close", "x", "", None, (WIDTH - 40, 11, WIDTH - 12, 39))] + items
        self.title, self._note, self._hot, self._dark = title, note, None, is_dark(theme)
        s, area = self._scale, self._forms.Screen.FromRectangle(owner).WorkingArea
        center = owner.Left + owner.Width / 2
        self._tail, self._up = WIDTH / 2, False
        image = self._image(None)
        x = min(max(center - image[1] / 2, area.Left - SHADOW * s / 2), area.Right - image[1] + SHADOW * s / 2)
        y = owner.Top + owner.Height * .19 - image[2] + (SHADOW - 3) * s
        if y < area.Top - SHADOW * s:
            y, self._up = owner.Bottom - SHADOW * s, True
        self._tail = (center - x) / s - SHADOW
        if self._up and y + image[2] > area.Bottom + SHADOW * s:  # no cabe ni arriba ni abajo: al costado, sin puntita
            self._tail, self._up = None, False
            x = owner.Left - image[1] + SHADOW * s if owner.Left - image[1] + SHADOW * s >= area.Left - SHADOW * s else owner.Right - SHADOW * s
            y = min(max(area.Top - SHADOW * s / 2, owner.Bottom - image[2] + SHADOW * s), area.Bottom - image[2] + SHADOW * s)
        self._clean()
        self._spot = round(x), round(y)
        self._since, self.visible, self._held = time.monotonic(), True, True
        self._rise(None, None)
        self._layer.form.Show()
        self._layer.front()
        self._timer.Start()

    def close(self):
        if self.visible:
            self.visible = False
            self._timer.Stop()
            self._layer.form.Hide()
            self._closed()

    def watch(self):
        """Se cierra al hacer clic en otro lado."""
        pressed = any(user32.GetAsyncKeyState(key) & 0x8000 for key in (1, 2))
        if self._held:  # todavía es el clic con el que se eligió el archivo
            self._held = pressed
        elif self.visible and pressed:
            cursor = self._forms.Cursor.Position
            _, width, height = self._image(self._hot)
            if not (0 <= cursor.X - self._spot[0] < width and 0 <= cursor.Y - self._spot[1] < height):
                self.close()

    def pick(self, number):
        if number is None or not self.visible:
            return
        action = self.items[number].action
        if self.items[number].drag and not action:  # esta es para arrastrar
            return
        self.close()
        if action:
            from System import Action

            def run():
                try:
                    action()
                except Exception:
                    logging.exception("Falló una opción de Calicó")
            self._layer.form.BeginInvoke(Action(run))

    # --- por dentro ---
    def _press(self, sender, event):
        self._pressed = event.X, event.Y, self._under(event.X, event.Y)

    def _move(self, sender, event):
        if event.Button == getattr(self._forms.MouseButtons, "None"):
            self._pressed = None
        elif self._pressed and self._pressed[2] is not None and max(abs(event.X - self._pressed[0]), abs(event.Y - self._pressed[1])) > 5:
            drag, self._pressed = self.items[self._pressed[2]].drag, None
            if drag:
                self.close()
                drag()
                return
        self._point_at(self._under(event.X, event.Y))

    def _image(self, hot):
        if hot not in self._cache:
            image = self._painter.draw(self.title, self._note, self.items, hot, self._tail, self._up, self._dark)
            self._cache[hot] = self._layer.bitmap(*image.size, pixels(image)), *image.size
        return self._cache[hot]

    def _clean(self):
        for bitmap, *_ in self._cache.values():
            free(bitmap)
        self._cache = {}

    def _rise(self, sender, event):
        part = min(1, (time.monotonic() - self._since) / .16)
        soft = 1 - (1 - part) ** 3
        bitmap, width, height = self._image(self._hot)
        away = round((1 - soft) * 14 * self._scale) * (-1 if self._up else 1)
        self._layer.paint(bitmap, width, height, (self._spot[0], self._spot[1] + away), round(255 * soft))
        if part == 1:
            self._timer.Stop()

    def _under(self, x, y):
        x, y = x / self._scale - SHADOW, y / self._scale - SHADOW - (TAIL if self._up else 0)
        return next((n for n, item in enumerate(self.items) if item.box[0] <= x < item.box[2] and item.box[1] <= y < item.box[3]), None)

    def _point_at(self, number):
        if self.visible and number != self._hot:
            self._hot = number
            self._layer.form.Cursor = self._forms.Cursors.Default if number is None else self._forms.Cursors.Hand
            if not self._timer.Enabled:
                self._layer.paint(*self._image(number), self._spot)

    def _key(self, sender, event):
        keys, count = self._forms.Keys, len(self.items)
        if event.KeyCode == keys.Escape:
            self.close()
        elif event.KeyCode in (keys.Down, keys.Right, keys.Tab):
            self._point_at(1 % count if self._hot is None else (self._hot + 1) % count)
        elif event.KeyCode in (keys.Up, keys.Left):
            self._point_at(count - 1 if self._hot is None else (self._hot - 1) % count)
        elif event.KeyCode in (keys.Enter, keys.Space):
            self.pick(self._hot)
