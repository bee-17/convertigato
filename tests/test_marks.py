"""Numerar, marca de agua y contraseña."""
import pymupdf
import pytest
from PIL import Image

from convertigato import tasks
from convertigato.jobs import Queue

OPTIONS = {"lang": "es", "dpi": 150, "image": "png"}


def paper(path, count, turn=0, crop=False, foot=""):
    with pymupdf.open() as pdf:
        for number in range(count):
            page = pdf.new_page()
            page.insert_text((72, 100), f"hoja {number}")
            page.insert_text((280, 815), foot)
            if crop:
                page.set_cropbox(pymupdf.Rect(40, 60, 500, 700))
            page.set_rotation(turn)
        pdf.save(path)
    return path


def dark(page):
    """El recuadro de lo oscuro, de 0 a 1, tal como se ve la página."""
    shot = page.get_pixmap()
    image = Image.frombytes("RGB", (shot.width, shot.height), shot.samples).convert("L").point(lambda n: 255 if n < 140 else 0)
    x0, y0, x1, y1 = image.getbbox()
    return x0 / shot.width, y0 / shot.height, x1 / shot.width, y1 / shot.height


def test_numbers_can_skip_the_cover(tmp_path):
    source = paper(tmp_path / "a.pdf", 4)
    before = source.read_bytes()
    path, note, _ = tasks.run("number", [source], tmp_path / "out", {**OPTIONS, "cover": "skip", "count": "of"})
    with pymupdf.open(path) as pdf:
        assert [page.get_text().split("\n")[1:-1] for page in pdf] == [[], ["1 de 3"], ["2 de 3"], ["3 de 3"]]
    assert path.name == "a - numerado.pdf" and note is None and source.read_bytes() == before
    with pymupdf.open(tasks.run("number", [source], tmp_path / "out", OPTIONS)[0]) as pdf:
        assert [page.get_text().split("\n")[1] for page in pdf] == ["1", "2", "3", "4"]


@pytest.mark.parametrize("crop", [False, True])
@pytest.mark.parametrize("turn", [0, 90, 180, 270])
@pytest.mark.parametrize("place", ["bottom", "corner", "top"])
def test_number_lands_where_it_should(tmp_path, turn, place, crop):
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        if crop:
            page.set_cropbox(pymupdf.Rect(40, 60, 500, 700))
        page.set_rotation(turn)
        pdf.save(tmp_path / "a.pdf")
    with pymupdf.open(tasks.run("number", [tmp_path / "a.pdf"], tmp_path / "out", {**OPTIONS, "place": place, "count": "of"})[0]) as pdf:
        x0, y0, x1, y1 = dark(pdf[0])
    assert x1 - x0 > y1 - y0  # al derecho
    assert abs((x0 + x1) / 2 - .5) < .01 if place == "bottom" else x1 > .85
    assert y1 < .1 if place == "top" else y0 > .9


def test_says_if_there_was_something_there(tmp_path):
    assert tasks.run("number", [paper(tmp_path / "a.pdf", 3, foot="pie de esta hoja")], tmp_path / "out", OPTIONS)[1] == "on_top"


@pytest.mark.parametrize("look", ["diagonal", "tiled"])
@pytest.mark.parametrize("turn", [0, 90])
def test_stamp_on_every_page(tmp_path, look, turn):
    source = paper(tmp_path / "a.pdf", 12, turn=turn)
    path, *_ = tasks.run("stamp", [source], tmp_path / "out", {**OPTIONS, "text": "BORRADOR ñ", "look": look, "strength": "strong"})
    with pymupdf.open(path) as pdf:
        assert all(len(page.get_images()) == 1 for page in pdf) and len({page.get_images()[0][0] for page in pdf}) == 1
        assert "hoja 3" in pdf[3].get_text()
        shot = pdf[5].get_pixmap()
        image = Image.frombytes("RGB", (shot.width, shot.height), shot.samples).convert("L")
        assert image.crop((round(shot.width * .4), round(shot.height * .4), round(shot.width * .6), round(shot.height * .6))).getextrema()[0] < 190
    assert path.stat().st_size < 400_000 and path.name == "a - con marca.pdf"


def test_stamp_a_photo_and_a_long_text(tmp_path):
    Image.new("RGB", (300, 500), "white").save(tmp_path / "f.png")
    path, *_ = tasks.run("stamp", [tmp_path / "f.png"], tmp_path / "out", {**OPTIONS, "text": "x" * 200})
    with Image.open(path) as image:
        assert image.size == (300, 500) and image.convert("L").getextrema()[0] < 240 and image.convert("L").getpixel((2, 2)) == 255
    with pytest.raises(tasks.Problem, match="no_stamp"):
        tasks.run("stamp", [tmp_path / "f.png"], tmp_path / "out", {**OPTIONS, "text": "  "})


def test_password_goes_on_and_comes_off(tmp_path):
    source, key = paper(tmp_path / "a.pdf", 2), "Ñandú 2026 ♡"
    shut, *_ = tasks.run("lock", [source], tmp_path / "out", {**OPTIONS, "key": key})
    assert tasks.locked(shut) and not tasks.locked(source) and shut.name == "a - con contraseña.pdf" and b"hoja" not in shut.read_bytes()
    with pytest.raises(tasks.Problem, match="wrong_key"):
        tasks.run("lock", [shut], tmp_path / "out", {**OPTIONS, "key": "otra", "take": True})
    with pytest.raises(tasks.Problem, match="password"):
        tasks.run("lock", [shut], tmp_path / "out", {**OPTIONS, "key": "otra"})
    with pytest.raises(tasks.Problem, match="not_locked"):
        tasks.run("lock", [source], tmp_path / "out", {**OPTIONS, "key": key, "take": True})
    with pytest.raises(tasks.Problem, match="no_key"):
        tasks.run("lock", [source], tmp_path / "out", OPTIONS)
    free, *_ = tasks.run("lock", [shut], tmp_path / "out", {**OPTIONS, "key": key, "take": True})
    assert free.name == "a - sin contraseña.pdf"
    with pymupdf.open(free) as pdf:
        assert not pdf.needs_pass and "hoja 1" in pdf[1].get_text()


def test_the_password_is_forgotten(tmp_path):
    import time
    queue = Queue()
    ids = queue.add([paper(tmp_path / "a.pdf", 1)])
    queue.start("lock", lambda source: tmp_path / "out", {**OPTIONS, "key": "secreta"}, ids)
    end = time.time() + 5
    while (queue.get(ids[0]).status != "done" or queue.get(ids[0]).options) and time.time() < end:
        time.sleep(.02)
    assert queue.get(ids[0]).status == "done" and not queue.get(ids[0]).options and "secreta" not in str(queue.snapshot())


def test_sample(tmp_path):
    for task in ("number", "stamp"):
        image, real = tasks.sample(task, None, {"text": "HOLA", "cover": "skip"})
        assert not real and image.convert("L").getextrema()[0] < 235
        image, real = tasks.sample(task, paper(tmp_path / "a.pdf", 1), {"text": "HOLA", "cover": "skip", "count": "of"})
        assert real and image.width == 360
