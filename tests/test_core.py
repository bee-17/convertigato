import threading
import time
from pathlib import Path

import docx
import pymupdf
import pytest
from PIL import Image

from convertigato import inbox, jobs, settings, tasks

OPTIONS = {"image": "png", "dpi": 72, "zip": "medium", "lang": "es"}


def make_pdf(path, count=3, password=None):
    with pymupdf.open() as pdf:
        for n in range(count):
            pdf.new_page().insert_text((72, 90), f"Página {n + 1} con texto de prueba para convertir", fontsize=12)
        extra = {"encryption": pymupdf.PDF_ENCRYPT_AES_256, "user_pw": password, "owner_pw": password} if password else {}
        pdf.save(path, **extra)
    return path


def test_word_keeps_text(tmp_path):
    path, note, _ = tasks.run("word", [make_pdf(tmp_path / "lab.pdf")], tmp_path / "out", OPTIONS)
    text = "\n".join(p.text for p in docx.Document(path).paragraphs)
    assert path.name == "lab.docx" and all(f"Página {n} con texto" in text for n in (1, 2, 3)) and note is None


def test_images_of_each_page_and_single(tmp_path):
    path, *_ = tasks.run("img", [make_pdf(tmp_path / "lab.pdf", 11)], tmp_path / "out", OPTIONS)
    assert len(list(path.iterdir())) == 11 and (path / "01.png").exists()
    path, *_ = tasks.run("img", [make_pdf(tmp_path / "uno.pdf", 1)], tmp_path / "out", {**OPTIONS, "image": "jpg"})
    assert path.name == "uno.jpg"


def test_transparent_png_to_jpg_gets_white(tmp_path):
    Image.new("RGBA", (20, 20), (0, 0, 0, 0)).save(tmp_path / "a.png")
    path, *_ = tasks.run("img", [tmp_path / "a.png"], tmp_path / "out", {**OPTIONS, "image": "jpg"})
    assert Image.open(path).getpixel((5, 5)) == (255, 255, 255)


def test_join_order_and_images(tmp_path):
    Image.new("RGB", (100, 200), "red").save(tmp_path / "foto.webp")
    path, *_ = tasks.run("join", [make_pdf(tmp_path / "b.pdf", 2), tmp_path / "foto.webp", make_pdf(tmp_path / "a.pdf", 1)], tmp_path / "out", OPTIONS)
    with pymupdf.open(path) as pdf:
        assert len(pdf) == 4 and pdf[2].get_images() and round(pdf[2].rect.height) == 1190 and "Página 1" in pdf[3].get_text()


def test_rotated_photo_stays_upright(tmp_path):
    exif = Image.Exif(); exif[274] = 6
    Image.new("RGB", (200, 100), "blue").save(tmp_path / "f.jpg", exif=exif)
    path, *_ = tasks.run("pdf", [tmp_path / "f.jpg"], tmp_path / "out", OPTIONS)
    with pymupdf.open(path) as pdf:
        assert pdf[0].rect.height > pdf[0].rect.width


def test_cut(tmp_path):
    source = make_pdf(tmp_path / "lab.pdf", 6)
    path, *_ = tasks.run("cut", [source], tmp_path / "out", {**OPTIONS, "pages": "1-3, 5"})
    assert sorted(len(pymupdf.open(p)) for p in path.iterdir()) == [1, 3]
    path, *_ = tasks.run("cut", [source], tmp_path / "out", {**OPTIONS, "pages": "2-4"})
    assert path.suffix == ".pdf" and len(pymupdf.open(path)) == 3


@pytest.mark.parametrize("text,error", [("hola", "bad_pages"), ("3-1", "no_pages"), ("9", "no_pages"), ("0", "no_pages"), ("1,,2", "bad_pages")])
def test_bad_pages(text, error):
    with pytest.raises(tasks.Problem, match=error):
        tasks.parse_pages(text, 5)


def test_compress(tmp_path):
    import os
    picture = Image.frombytes("RGB", (1600, 1600), os.urandom(1600 * 1600 * 3))
    picture.save(tmp_path / "f.png")
    with pymupdf.open() as pdf:
        pdf.new_page().insert_image(pymupdf.Rect(50, 50, 350, 350), filename=str(tmp_path / "f.png"))
        pdf.save(tmp_path / "grande.pdf")
    path, note, _ = tasks.run("zip", [tmp_path / "grande.pdf"], tmp_path / "out", OPTIONS)
    assert path.stat().st_size < (tmp_path / "grande.pdf").stat().st_size / 3 and note is None


def test_problems_leave_nothing_behind(tmp_path):
    (tmp_path / "malo.pdf").write_bytes(b"no soy un pdf")
    with pymupdf.open() as pdf:
        pdf.new_page(); pdf.save(tmp_path / "vacio.pdf")
    for name, error in (("malo.pdf", "bad_file"), ("vacio.pdf", "no_text"), ("nada.pdf", "missing"), (make_pdf(tmp_path / "clave.pdf", 1, "x").name, "password")):
        with pytest.raises(tasks.Problem, match=error):
            tasks.run("word", [tmp_path / name], tmp_path / "out", OPTIONS)
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").iterdir())


def test_never_overwrites(tmp_path):
    source = make_pdf(tmp_path / "lab.pdf", 1)
    names = [tasks.run("word", [source], tmp_path / "out", OPTIONS)[0].name for _ in range(3)]
    assert names == ["lab.docx", "lab (2).docx", "lab (3).docx"]


def wait_for(check):
    limit = time.monotonic() + 15
    while not check():
        assert time.monotonic() < limit
        time.sleep(.02)


def test_queue(tmp_path):
    ended = threading.Event()
    line = jobs.Queue(lambda batch: ended.set())
    Image.new("RGB", (30, 30)).save(tmp_path / "f.png")
    ids = line.add([make_pdf(tmp_path / "a.pdf"), tmp_path / "f.png", make_pdf(tmp_path / "b.pdf")])
    assert line.add([tmp_path / "a.pdf"]) == ids[:1]  # no repite
    assert line.start("cut", lambda source: tmp_path / "out", OPTIONS) == (2, 1)
    assert ended.wait(20)
    assert [job["status"] for job in line.snapshot()] == ["done", "waiting", "done"]
    line.again(ids[0]); line.move(line.snapshot()[1]["id"], -1)
    assert [job["title"] for job in line.snapshot()][:2] == ["f.png", "a.pdf"]
    ended.clear()
    assert line.start("join", lambda source: tmp_path / "out", OPTIONS) == (1, 0) and ended.wait(20)
    assert [job["status"] for job in line.snapshot()] == ["done", "done"]


def test_cancel(tmp_path, monkeypatch):
    def slow(task, sources, folder, options, step):
        for n in range(1000):
            step(n, 1000); time.sleep(.01)
    monkeypatch.setattr(tasks, "run", slow)
    line = jobs.Queue()
    job_id = line.add([make_pdf(tmp_path / "a.pdf")])[0]
    line.start("word", lambda source: tmp_path, OPTIONS)
    wait_for(lambda: line.get(job_id).status == "working")
    line.cancel(job_id)
    wait_for(lambda: line.get(job_id).status == "cancelled")


def test_inbox_groups(tmp_path):
    inbox.leave("word", ["a.pdf"], tmp_path); inbox.leave("word", ["b.pdf"], tmp_path); inbox.leave("", ["c.png"], tmp_path)
    assert inbox.collect(tmp_path) == [("word", ["a.pdf", "b.pdf"]), ("", ["c.png"])] and not inbox.collect(tmp_path)


def test_settings_ignore_nonsense(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"lang": "xx", "dpi": 300, "zip": "strong", "notify": 1}', "utf-8")
    values = settings.load(path)
    assert values["lang"] in ("es", "en") and values["dpi"] == 300 and values["zip"] == "strong" and values["notify"] is True


def test_the_cat_can_have_another_name(tmp_path):
    from convertigato import settings
    path = tmp_path / "settings.json"
    path.write_text('{"cat": " Michi "}', "utf-8")
    values = settings.read(path)
    assert values["cat"] == "Michi" and settings.named("Que Calicó descanse", values) == "Que Michi descanse"
    assert settings.named("Let Calico rest", settings.defaults()) == "Let Calico rest"
