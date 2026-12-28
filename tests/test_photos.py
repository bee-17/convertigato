"""Quitar el fondo y el escáner."""
import io

import numpy
import pymupdf
import pytest
from PIL import Image, ImageDraw, ImageFilter

from convertigato import cutout, scan, tasks

OPTIONS = {"lang": "es", "dpi": 150, "image": "png"}
real = pytest.mark.skipif(not (cutout.MODELS / "birefnet.onnx").exists(), reason="falta el modelo")


def ball(size=(900, 700)):
    image = Image.linear_gradient("L").resize(size).point(lambda n: 150 + n // 4).convert("RGB")
    pen = ImageDraw.Draw(image)
    pen.ellipse((300, 180, 620, 500), fill="#c62828")
    pen.ellipse((370, 240, 440, 310), fill="#ef7b7b")
    return image


def desk_photo(corners, size=(1200, 1600), shadow=True, desk="#6b4a33"):
    """La foto de una hoja sobre una mesa, vista de lado."""
    page = Image.new("RGB", (840, 1188), "#f4f1ea")
    pen = ImageDraw.Draw(page)
    pen.rectangle((60, 60, 300, 110), fill="black")  # arriba a la izquierda
    for row in range(16):
        pen.line((60, 200 + row * 55, 780, 200 + row * 55), fill="#333", width=5)
    wide, high = page.size
    rows = []
    for (x, y), (u, v) in zip(corners, ((0, 0), (wide, 0), (wide, high), (0, high))):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
    solved = numpy.linalg.solve(numpy.array(rows, float), numpy.array([0, 0, wide, 0, wide, high, 0, high], float))
    photo = Image.new("RGB", size, desk)
    mask = Image.new("L", size)
    ImageDraw.Draw(mask).polygon(corners, fill=255)
    photo.paste(page.transform(size, Image.PERSPECTIVE, tuple(solved), Image.BICUBIC), mask=mask)
    if shadow:
        dark = Image.new("L", size, 255)
        ImageDraw.Draw(dark).polygon([(0, 0), (700, 0), (300, 1600), (0, 1600)], fill=150)
        photo = Image.composite(photo, Image.new("RGB", size), dark.filter(ImageFilter.GaussianBlur(60)))
    noise = numpy.random.default_rng(1).normal(0, 4, (size[1], size[0], 3))
    return Image.fromarray((numpy.asarray(photo, float) + noise).clip(0, 255).astype("uint8"))


@real
def test_cuts_out_the_object(tmp_path):
    ball().save(tmp_path / "pelota.jpg", quality=95)
    path, *_ = tasks.run("bare", [tmp_path / "pelota.jpg"], tmp_path / "out", OPTIONS)
    with Image.open(path) as image:
        alpha = image.getchannel("A")
        assert path.name == "pelota - sin fondo.png" and image.size == (900, 700)
        assert alpha.getpixel((460, 420)) > 240 and alpha.getpixel((40, 40)) < 10 and alpha.getpixel((850, 650)) < 10


def camera(shape=(210, 297), tilt=(28, 9, 6), size=(1200, 1600), lens=1.15):
    """Las esquinas de una hoja vista por una cámara inclinada."""
    a, b, c = numpy.radians(tilt)
    turn = numpy.array([[numpy.cos(c), -numpy.sin(c), 0], [numpy.sin(c), numpy.cos(c), 0], [0, 0, 1]]) @ numpy.array([[numpy.cos(b), 0, numpy.sin(b)], [0, 1, 0], [-numpy.sin(b), 0, numpy.cos(b)]]) @ numpy.array([[1, 0, 0], [0, numpy.cos(a), -numpy.sin(a)], [0, numpy.sin(a), numpy.cos(a)]])
    wide, high = shape
    points = (turn @ numpy.array([[-wide / 2, -high / 2, 0], [wide / 2, -high / 2, 0], [wide / 2, high / 2, 0], [-wide / 2, high / 2, 0]]).T).T + [0, 0, max(shape) * 1.6]
    focal = lens * max(size)
    return [(focal * x / z + size[0] / 2, focal * y / z + size[1] / 2) for x, y, z in points]


@pytest.mark.parametrize("shape", [(210, 297), (85.6, 54), (200, 200), (148, 210)])
@pytest.mark.parametrize("tilt", [(28, 9, 6), (-20, 15, -8), (35, 0, 0), (0, 0, 5), (2, 1, 0)])
def test_keeps_the_real_proportion(shape, tilt):
    corners = camera(shape, tilt, lens=.8 if tilt == (35, 0, 0) else 1.15)
    flat = scan.flatten(Image.new("RGB", (1200, 1600)), [[x / 1199, y / 1599] for x, y in corners], "photo")
    assert abs(flat.width / flat.height / (shape[0] / shape[1]) - 1) < .06


def given(size=(900, 700)):
    mask = Image.new("L", size)
    ImageDraw.Draw(mask).ellipse((300, 180, 620, 500), fill=255)
    buffer = io.BytesIO()
    mask.save(buffer, "PNG")
    return buffer.getvalue()


def test_square_on_a_color(tmp_path):
    ball().save(tmp_path / "p.png")
    path, *_ = tasks.run("bare", [tmp_path / "p.png"], tmp_path / "out", {**OPTIONS, "mask": given(), "back": "white", "frame": "square", "shade": "soft"})
    with Image.open(path) as image:
        assert path.suffix == ".jpg" and image.width == image.height and image.getpixel((3, 3)) == (255, 255, 255)
        assert image.getpixel((image.width // 2, image.height // 2))[0] > 150 and image.getpixel((image.width // 2, image.height // 2))[1] < 80
        assert min(image.getpixel((image.width // 2, y))[2] for y in range(int(image.height * .915), int(image.height * .95))) < 250  # la sombra
    assert cutout.color("#12ab9F") == "#12ab9F" and cutout.color("red; x") is None and cutout.color(None) is None


def test_nothing_left(tmp_path):
    ball().save(tmp_path / "p.png")
    buffer = io.BytesIO()
    Image.new("L", (90, 70)).save(buffer, "PNG")
    with pytest.raises(tasks.Problem, match="no_object"):
        tasks.run("bare", [tmp_path / "p.png"], tmp_path / "out", {**OPTIONS, "mask": buffer.getvalue()})


@pytest.mark.parametrize("corners, shadow, desk", [
    ([(200, 220), (1010, 260), (1090, 1420), (130, 1380)], True, "#6b4a33"),
    ([(300, 200), (1050, 330), (900, 1450), (150, 1290)], True, "#2f3b46"),
    ([(180, 150), (1020, 150), (1020, 1340), (180, 1340)], False, "#b9b2a6"),
])
def test_finds_the_page(corners, shadow, desk):
    found = scan.corners(desk_photo(corners, shadow=shadow, desk=desk))
    for (x, y), (u, v) in zip(found, corners):
        assert abs(x * 1200 - u) < 22 and abs(y * 1600 - v) < 22


def test_no_page_means_the_whole_photo():
    assert scan.corners(Image.new("RGB", (400, 300), "#889988")) == scan.WHOLE


@pytest.mark.parametrize("look", ["color", "gray", "ink"])
def test_straight_and_without_shadow(look):
    corners = camera()
    flat = scan.flatten(desk_photo(corners), [[x / 1199, y / 1599] for x, y in corners], look).convert("L")
    assert abs(flat.height / flat.width - 297 / 210) < .01
    at = lambda x, y: numpy.asarray(flat.crop([round(v) for v in ((x - .01) * flat.width, (y - .005) * flat.height, (x + .01) * flat.width, (y + .005) * flat.height)])).mean()
    assert at(.2, .07) < 60  # el cuadro negro
    assert min(at(x, y) for x in (.05, .5, .95) for y in (.13, .97)) > 240  # el papel, también donde había sombra


def test_photos_to_one_pdf(tmp_path):
    corners = camera()
    for name in "ab":
        desk_photo(corners).save(tmp_path / f"{name}.jpg")
    path, _, grade = tasks.run("scan", [tmp_path / "a.jpg", tmp_path / "b.jpg"], tmp_path / "out", {**OPTIONS, "sheets": [{"corners": [[x / 1199, y / 1599] for x, y in corners], "turn": 90, "look": "ink"}, {}]})
    with pymupdf.open(path) as pdf:
        assert path.name == "a - escaneado.pdf" and grade["pages"] == 2 and [round(page.rect.width) for page in pdf] == [842, 595]
        shot = pdf[0].get_pixmap()
        turned = Image.frombytes("RGB", (shot.width, shot.height), shot.samples).convert("L")
        assert turned.getpixel((round(shot.width * .93), round(shot.height * .2))) < 90  # girada a la derecha: lo de arriba a la izquierda queda arriba a la derecha


@pytest.mark.parametrize("tilt, desk", [((28, 9, 6), "#6b4a33"), ((-20, 12, -8), "#2f3b46"), ((5, 2, 3), "#8f8a80")])
def test_the_desk_does_not_show(tilt, desk):
    photo = desk_photo(camera(tilt=tilt), desk=desk)
    flat = numpy.asarray(scan.flatten(photo, scan.corners(photo), "photo").convert("L").resize((420, 594)), float)
    middle = [flat[0, 40:-40], flat[-1, 40:-40], flat[40:-40, 0], flat[40:-40, -1]]
    inside = [flat[8, 40:-40], flat[-9, 40:-40], flat[40:-40, 8], flat[40:-40, -9]]
    assert all((abs(edge - paper) < 40).mean() > .93 for edge, paper in zip(middle, inside))


def two_toys(size=(1000, 700)):
    image = Image.new("RGB", size, "#d9cfc0")
    pen = ImageDraw.Draw(image)
    pen.ellipse((120, 200, 420, 500), fill="#c62828")
    pen.rounded_rectangle((600, 220, 860, 480), 30, fill="#1e5fb3")
    pen.ellipse((690, 310, 770, 390), fill="#ffd54f")
    return image.filter(ImageFilter.GaussianBlur(1))


@real
def test_each_object_by_itself():
    image = two_toys()
    auto = Image.new("L", image.size)
    ImageDraw.Draw(auto).ellipse((120, 200, 420, 500), fill=255)  # el recorte automático solo vio la pelota
    objects = cutout.Objects(image, auto)
    ball, wide = objects.cut(.27, .5)
    assert ball.getpixel((270, 350)) > 240 and ball.getpixel((730, 450)) < 10 and wide.getpixel((118, 350)) == 255
    box, _ = objects.cut(.63, .4)
    assert box.getpixel((640, 440)) > 240 and box.getpixel((270, 350)) < 10
    sizes = [int(objects.pick(.73, .5, step)[2].sum()) for step in (-3, 3)]
    assert sizes[0] < sizes[1]  # con la rueda: el círculo o toda la caja


def test_uses_what_the_pc_can_take(monkeypatch, tmp_path):
    for name in ("birefnet", "isnet"):
        (tmp_path / f"{name}.onnx").touch()
    monkeypatch.setattr(cutout, "MODELS", tmp_path)
    for card, free, best in ((6, 5, ("birefnet", True)), (6, 2, ("isnet", False)), (0, 12, ("birefnet", False)), (0, 5, ("isnet", False))):
        monkeypatch.setattr(cutout, "card_memory", lambda: card)
        monkeypatch.setattr(cutout, "free_memory", lambda: free)
        assert cutout.engines()[0] == best and cutout.engines()[-1] == ("isnet", False)


@real
def test_the_simple_one_covers_for_the_big_one(monkeypatch):
    monkeypatch.setattr(cutout, "engines", lambda: [("no-existe", True), ("isnet", False)])
    alpha = cutout.mask(ball())
    assert alpha.getpixel((460, 420)) > 230 and alpha.getpixel((40, 40)) < 20


def test_the_old_background_does_not_stain_the_edge():
    image = Image.new("RGBA", (200, 200), (0, 255, 0, 0))
    pixels = numpy.asarray(image).copy()
    pixels[:, :100] = (200, 0, 0, 255)
    pixels[:, 100:103] = (100, 128, 0, 128)  # mitad rojo, mitad fondo verde
    red, green, _, alpha = cutout.clean_edges(Image.fromarray(pixels)).getpixel((101, 100))
    assert red > 160 and green < 60 and alpha == 128


@real
def test_a_small_loose_piece_goes_whole():
    image = two_toys()
    auto = Image.new("L", image.size)
    pen = ImageDraw.Draw(auto)
    pen.ellipse((120, 200, 420, 500), fill=255)
    pen.ellipse((690, 310, 770, 390), fill=255)
    pen.ellipse((775, 340, 790, 355), fill=60)  # migaja borrosa
    pen.line((676, 340, 676, 360), fill=255, width=2)  # y una rayita suelta
    fine, wide = cutout.Objects(image, auto).cut(.73, .5)
    assert fine.getpixel((730, 350)) > 240 and wide.getpixel((782, 347)) == 255 and wide.getpixel((676, 350)) == 255 and wide.getpixel((270, 350)) == 0
