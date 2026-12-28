"""Quitar el fondo de una foto. Lo hacen modelos que viven en la app: nada sale de la PC.

BiRefNet recorta lo principal; SAM reconoce cada objeto por separado, para elegirlos con un clic.
Si la PC no tiene memoria para BiRefNet, recorta ISNet, que es más simple."""
import ctypes
import logging
import re
import threading
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

MODELS = Path(__file__).parents[1] / "modelos"
SIDE = 1024  # la medida que piden los modelos
COLORS = {"white": "#ffffff", "pink": "#ffdbe4", "mint": "#d3efe2", "lilac": "#e5dcf8", "black": "#17171c"}
REST = 20  # segundos que el modelo queda listo por si viene otra foto
_one = threading.Lock()
_ready = {"name": None, "session": None, "timer": None}


class Missing(Exception):
    pass


def free_memory():
    """Gigas libres ahora mismo."""
    class Status(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(name, ctypes.c_ulonglong) for name in ("total", "free", "a", "b", "c", "d", "e")]
    status = Status(size=ctypes.sizeof(Status))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return status.free / 2 ** 30


def card_memory():
    """Gigas de la tarjeta de video más grande."""
    import winreg
    root, best = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}", 0
    for number in range(12):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f"{root}\\{number:04}") as key:
                best = max(best, int(winreg.QueryValueEx(key, "HardwareInformation.qwMemorySize")[0]))
        except (OSError, TypeError, ValueError):
            continue
    return best / 2 ** 30


def engines():
    """Con qué intentar, de mejor a más simple, según lo que aguanta la PC."""
    free, found = free_memory(), []
    if (MODELS / "birefnet.onnx").exists():
        if card_memory() > 3.5 and free > 3.2:
            found.append(("birefnet", True))
        if free > 7.5:
            found.append(("birefnet", False))
    if (MODELS / "isnet.onnx").exists():
        found.append(("isnet", False))
    return found


def open_model(name, card=False):
    import onnxruntime
    onnxruntime.set_default_logger_severity(3)
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 4  # deja libre parte de la PC
    options.enable_cpu_mem_arena = options.enable_mem_pattern = False
    options.add_session_config_entry("session.disable_prepacking", "1")
    card = card and "DmlExecutionProvider" in onnxruntime.get_available_providers()
    providers = [("DmlExecutionProvider", {"performance_preference": "high_performance"})] if card else []
    return onnxruntime.InferenceSession(str(MODELS / f"{name}.onnx"), options, providers=[*providers, "CPUExecutionProvider"], disabled_optimizers=["ConstantFolding"])


def drop():
    """Suelta el modelo y su memoria."""
    with _one:
        _ready.update(name=None, session=None)


def look(name, card, image):
    import numpy
    if _ready["timer"]:
        _ready["timer"].cancel()
    if _ready["name"] != (name, card):
        _ready.update(name=None, session=None)
        _ready.update(session=open_model(name, card), name=(name, card))
    pixels = numpy.asarray(image.convert("RGB").resize((SIDE, SIDE), Image.LANCZOS), numpy.float32) / 255
    pixels = (pixels - MEAN()) / SPREAD() if name == "birefnet" else pixels - .5
    session = _ready["session"]
    found = session.run(None, {session.get_inputs()[0].name: pixels.transpose(2, 0, 1)[None].astype(numpy.float32)})[0].squeeze().astype(numpy.float32)
    _ready["timer"] = threading.Timer(REST, drop)
    _ready["timer"].daemon = True
    _ready["timer"].start()
    if name == "isnet":
        low, high = float(found.min()), float(found.max())
        found = ((found - low) / max(high - low, 1e-4) - .1) / .8 * (high - low > 1e-4)
    elif found.min() < -.01 or found.max() > 1.01:
        found = 1 / (1 + numpy.exp(-found))
    return found


def MEAN():
    import numpy
    return numpy.array([.485, .456, .406], numpy.float32)


def SPREAD():
    import numpy
    return numpy.array([.229, .224, .225], numpy.float32)


def mask(image):
    """Qué es objeto (blanco) y qué es fondo (negro), del tamaño de la foto."""
    import numpy
    last = Missing()
    with _one:
        for name, card in engines():
            try:
                found = look(name, card, image)
                if not numpy.isfinite(found).all():
                    raise ValueError("resultado roto")
                small = Image.fromarray((((found - .04) / .92).clip(0, 1) * 255).astype("uint8"))
                return small.resize(image.size, Image.LANCZOS)
            except Exception as error:  # sin memoria o con una tarjeta que no puede: sigue el más simple
                logging.warning("No pudo %s (%s): %s", name, "tarjeta" if card else "procesador", type(error).__name__)
                _ready.update(name=None, session=None)
                last = error
    raise last


def smooth(image, alpha, reach=6):
    """Pega el borde del recorte al borde que se ve en la foto (filtro guiado)."""
    import cv2
    import numpy
    guide = cv2.cvtColor(numpy.asarray(image.convert("RGB")), cv2.COLOR_RGB2GRAY).astype(numpy.float32) / 255
    alpha = alpha.astype(numpy.float32)
    mean = lambda values: cv2.boxFilter(values, -1, (2 * reach + 1, 2 * reach + 1))
    gray, shape = mean(guide), mean(alpha)
    slope = (mean(guide * alpha) - gray * shape) / (mean(guide * guide) - gray * gray + 1e-3)
    return ((mean(slope) * guide + mean(shape - slope * gray) - .15) / .7).clip(0, 1)


class Objects:
    """Los objetos de una foto. Mira una vez y después responde al toque qué hay en cada punto."""

    def __init__(self, image, auto):
        import cv2
        import numpy
        if not (MODELS / "vision_encoder.onnx").exists():
            raise Missing
        self.image, self.auto = image, numpy.asarray(auto, numpy.float32) / 255
        pixels = (numpy.asarray(image.convert("RGB").resize((SIDE, SIDE), Image.LANCZOS), numpy.float32) / 255 - MEAN()) / SPREAD()
        seen = open_model("vision_encoder").run(None, {"pixel_values": pixels.transpose(2, 0, 1)[None]})
        self._seen = {f"image_embeddings.{n}": part for n, part in enumerate(seen)}
        self._answer = open_model("prompt_encoder_mask_decoder")
        solid = (cv2.resize(self.auto, (256, 256), interpolation=cv2.INTER_AREA) > .5).astype(numpy.uint8)
        self._parts = cv2.connectedComponents(solid, connectivity=4)[1]
        faint = cv2.dilate((self.auto > .02).astype(numpy.uint8), numpy.ones((3, 3), numpy.uint8)).astype(numpy.float32)
        self._halo = cv2.connectedComponents((cv2.resize(faint, (256, 256), interpolation=cv2.INTER_AREA) > 0).astype(numpy.uint8), connectivity=8)[1]
        self._last = None, None

    def at(self, x, y):
        """Lo que hay en ese punto, de lo más chico a lo más grande, y cuál es el más probable. En cuadros de 256."""
        import numpy
        spot = round(x, 3), round(y, 3)
        if self._last[0] == spot:
            return self._last[1]
        scores, shapes, _ = self._answer.run(None, {"input_points": numpy.array([[[[x * SIDE, y * SIDE]]]], numpy.float32), "input_labels": numpy.ones((1, 1, 1), numpy.int64),
                                                    "input_boxes": numpy.zeros((1, 0, 4), numpy.float32), **self._seen})
        column, row = min(255, int(x * 256)), min(255, int(y * 256))
        found = []
        for score, logits in zip(scores.reshape(-1), shapes.reshape(-1, 256, 256)):
            whole = self._joined(logits > 0, row, column)
            if whole.sum() > 12:
                found.append([float(score), whole, logits])
        best = max(range(len(found)), key=lambda n: found[n][0], default=None)
        pick = found[best][1] if best is not None else None
        part = self._parts[row, column]
        if part:  # una pieza entera de lo que ya recortó
            whole = self._parts == part
            small = whole.sum() < .15 * (self._parts > 0).sum()  # una pieza chica y suelta va siempre entera
            sure = not small and pick is not None and found[best][0] > .9 and .25 < (pick & whole).sum() / whole.sum() < .8
            if not sure:
                pick = whole
            found.append([1, whole, None])
        found.sort(key=lambda one: one[1].sum())
        levels = []
        for one in found:
            same = levels and (one[1] & levels[-1][1]).sum() / (one[1] | levels[-1][1]).sum() > .88
            if same and one[2] is None:
                levels[-1] = one
            elif not same:
                levels.append(one)
        choice = max(range(len(levels)), key=lambda n: (levels[n][1] & pick).sum() / (levels[n][1] | pick).sum(), default=0) if pick is not None else 0
        self._last = spot, (levels, choice)
        return self._last[1]

    def _crumbs(self, wide):
        """Las rayitas y puntitos sueltos que quedan muy cerca: se van con el objeto."""
        import cv2
        import numpy
        reach = max(5, max(self.image.size) // 30) | 1
        near = cv2.dilate(wide, numpy.ones((reach, reach), numpy.uint8)) > 0
        _, names, sizes, _ = cv2.connectedComponentsWithStats(((self.auto > .02) & (wide == 0)).astype(numpy.uint8), connectivity=8)
        tiny = [n for n in numpy.unique(names[near]) if n and sizes[n, cv2.CC_STAT_AREA] < self.auto.size * .001]
        return cv2.dilate(numpy.isin(names, tiny).astype(numpy.uint8) * 255, numpy.ones((3, 3), numpy.uint8))

    @staticmethod
    def _joined(shape, row, column):
        """Solo lo que está pegado al punto, sin migajas sueltas."""
        import cv2
        import numpy
        names = cv2.connectedComponents(shape.astype(numpy.uint8), connectivity=8)[1]
        near = names[max(0, row - 2):row + 3, max(0, column - 2):column + 3]
        near = near[near > 0]
        return names == numpy.bincount(near).argmax() if near.size else numpy.zeros_like(shape)

    def pick(self, x, y, step=0):
        """(nivel, cuántos hay, forma de 256×256). `step`: más grande o más chico que el probable."""
        levels, choice = self.at(x, y)
        if not levels:
            return 0, 0, None
        level = min(len(levels) - 1, max(0, choice + step))
        return level, len(levels), levels[level][1]

    def cut(self, x, y, step=0):
        """El recorte fino de ese objeto y otro un poco más ancho, para poder quitarlo sin dejar borde."""
        import cv2
        import numpy
        level, count, shape = self.pick(x, y, step)
        if shape is None:
            return None
        logits, size = self.at(x, y)[0][level][2], self.image.size
        around = cv2.resize(cv2.dilate(shape.astype(numpy.uint8), numpy.ones((5, 5), numpy.uint8)).astype(numpy.float32), size, interpolation=cv2.INTER_LINEAR)
        inside = shape & (cv2.resize(self.auto, (256, 256), interpolation=cv2.INTER_AREA) > .5)
        if logits is None:  # el borde del recorte automático ya es fino
            fine = self.auto * (around > .3)
        else:
            fine = (cv2.resize(logits, size, interpolation=cv2.INTER_CUBIC) > 0) & (around > .5)
            fine = smooth(self.image, fine)
            if inside.sum() > .9 * shape.sum():
                fine = numpy.minimum(fine, self.auto)
        wide = cv2.dilate((fine > .1).astype(numpy.uint8), numpy.ones((7, 7), numpy.uint8)) * 255
        halo = numpy.isin(self._halo, numpy.unique(self._halo[shape])) & (self._halo > 0)
        if not (halo & (self._parts > 0) & ~shape).any():  # está solo: se va también lo borroso de alrededor
            wide = numpy.maximum(wide, cv2.resize(cv2.dilate(halo.astype(numpy.uint8), numpy.ones((3, 3), numpy.uint8)) * 255, size, interpolation=cv2.INTER_NEAREST))
        wide = numpy.maximum(wide, self._crumbs(wide))
        return Image.fromarray((fine * 255).astype("uint8")), Image.fromarray(wide)


def clean_edges(cut):
    """En el borde se cuela el color del fondo viejo: lo cambia por el del objeto."""
    import cv2
    import numpy
    pixels = numpy.asarray(cut).astype(numpy.float32)
    alpha = pixels[:, :, 3]
    solid = (alpha > 245).astype(numpy.float32)
    if not solid.any() or not ((alpha > 0) & (alpha <= 245)).any():
        return cut
    reach = max(1.2, max(cut.size) / 500)
    weight = cv2.GaussianBlur(solid, (0, 0), reach)
    near = cv2.GaussianBlur(pixels[:, :, :3] * solid[:, :, None], (0, 0), reach) / numpy.maximum(weight, 1e-3)[:, :, None]
    mix = ((1 - alpha / 255) * 1.6).clip(0, 1) * (weight > .02) * (alpha > 0)
    pixels[:, :, :3] = pixels[:, :, :3] * (1 - mix[:, :, None]) + near * mix[:, :, None]
    return Image.fromarray(pixels.clip(0, 255).astype("uint8"))


def color(back):
    """El color de fondo, o None si va transparente."""
    if back in COLORS:
        return COLORS[back]
    return back if isinstance(back, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", back) else None


def compose(image, alpha, back="clear", frame="same", shade="none"):
    """La foto recortada, sobre el fondo elegido. `square`: centrada, como para una tienda."""
    cut = image.convert("RGB").convert("RGBA")
    if "A" in image.mode:  # lo que ya era transparente sigue igual
        from PIL import ImageChops
        alpha = ImageChops.multiply(alpha, image.convert("RGBA").getchannel("A"))
    cut.putalpha(alpha)
    cut = clean_edges(cut)
    box = alpha.point(lambda n: 255 if n > 40 else 0).getbbox() or (0, 0, *image.size)
    if frame == "square":
        cut = cut.crop(box)
        side = round(max(cut.size) * 1.2)
        place = (side - cut.width) // 2, (side - cut.height) // 2
        size, box = (side, side), (place[0], place[1], place[0] + cut.width, place[1] + cut.height)
    else:
        size, place = image.size, (0, 0)
    result = Image.new("RGBA", size, color(back) or (255, 255, 255, 0))
    if shade == "soft":
        wide = box[2] - box[0]
        dark = Image.new("L", size)
        ImageDraw.Draw(dark).ellipse((box[0] + wide * .08, box[3] - wide * .055, box[2] - wide * .08, box[3] + wide * .035), fill=120)
        layer = Image.new("RGBA", size, (20, 20, 30, 0))
        layer.putalpha(dark.filter(ImageFilter.GaussianBlur(max(1, wide * .022))))
        result.alpha_composite(layer)
    result.alpha_composite(cut, place)
    return result if color(back) is None else result.convert("RGB")
