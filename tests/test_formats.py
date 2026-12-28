"""Imágenes que son casi todo dibujo, formatos nuevos, PowerPoint, Excel y con qué se abre cada cosa."""
import docx
import pptx
import pymupdf
import pytest
from PIL import Image, ImageDraw, ImageFont

from convertigato import sheets, shell, tasks

OPTIONS = {"lang": "es", "dpi": 150, "image": "png"}


def drawing(path, text="Convertigato", size=(607, 320)):
    image = Image.new("RGB", size, "#bfe5d3")
    pen = ImageDraw.Draw(image)
    pen.rectangle((210, 120, 420, 260), fill="#a9d9f0")
    pen.text((290, 50), text, "#1f3b35", ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 40))
    image.save(path)
    return path


def with_table(path, pages=1):
    with pymupdf.open() as pdf:
        for number in range(pages):
            page = pdf.new_page()
            top, rows = (100, 24) if pages > 1 and not number else (60, 4) if pages > 1 else (100, 4)
            for y in range(rows + 1):
                page.draw_line((60, top + y * 28), (460, top + y * 28))
            for x in range(3):
                page.draw_line((60 + x * 200, top), (60 + x * 200, top + rows * 28))
            for y in range(rows):
                for x, text in enumerate(("Producto", "Precio") if not y else (f"Cosa {number}-{y}", f"{y},250.50")):
                    page.insert_text((66 + x * 200, top + 18 + y * 28), text)
        pdf.save(path)
    return path


def test_drawing_keeps_its_picture_in_word(tmp_path):
    path, note, _ = tasks.run("word", [drawing(tmp_path / "captura.png")], tmp_path / "out", OPTIONS)
    word = docx.Document(path)
    assert note == "picture" and len(word.inline_shapes) == 1 and "Convertigato" in " ".join(p.text for p in word.paragraphs)


def test_drawing_without_text_is_not_an_error(tmp_path):
    path, note, _ = tasks.run("word", [drawing(tmp_path / "dibujo.png", "")], tmp_path / "out", OPTIONS)
    assert note == "picture" and len(docx.Document(path).inline_shapes) == 1


@pytest.mark.parametrize("ending", ["gif", "bmp", "tiff", "avif"])
def test_other_image_formats(tmp_path, ending):
    source = drawing(tmp_path / f"foto.{ending}")
    with pymupdf.open(tasks.run("pdf", [source], tmp_path / "out", OPTIONS)[0]) as pdf:
        assert len(pdf) == 1 and pdf[0].get_image_info()
    with Image.open(tasks.run("img", [source], tmp_path / "out", OPTIONS)[0]) as image:
        assert image.format == "PNG" and image.size == (607, 320)


def test_tiff_with_many_sheets(tmp_path):
    Image.new("RGB", (300, 400), "white").save(tmp_path / "fax.tif", save_all=True, append_images=[Image.new("RGB", (300, 400), "red")] * 2)
    with pymupdf.open(tasks.run("pdf", [tmp_path / "fax.tif"], tmp_path / "out", OPTIONS)[0]) as pdf:
        assert len(pdf) == 3


def test_photos_to_one_deck(tmp_path):
    photos = [drawing(tmp_path / "a.png"), drawing(tmp_path / "b.png", size=(300, 900))]
    deck = pptx.Presentation(tasks.run("ppt", photos, tmp_path / "out", OPTIONS)[0])
    assert len(deck.slides) == 2
    for slide in deck.slides:
        shape = slide.shapes[0]
        assert shape.left >= 0 and shape.top >= 0 and shape.left + shape.width <= deck.slide_width + 9 and shape.top + shape.height <= deck.slide_height + 9


def test_pdf_to_deck_keeps_shape(tmp_path):
    deck = pptx.Presentation(tasks.run("ppt", [with_table(tmp_path / "t.pdf", 2)], tmp_path / "out", OPTIONS)[0])
    assert len(deck.slides) == 2 and abs(deck.slide_height / deck.slide_width - 842 / 595) < .01


def test_table_to_excel(tmp_path):
    path, _, grade = tasks.run("xls", [with_table(tmp_path / "t.pdf")], tmp_path / "out", OPTIONS)
    assert path.name == "t.xlsx" and grade == {"sheets": 1}
    with pymupdf.open(tmp_path / "t.pdf") as pdf:
        (page, rows), = sheets.tables(pdf)
    assert page == 1 and rows[:2] == [["Producto", "Precio"], ["Cosa 0-1", "1,250.50"]]


def test_table_that_continues_is_joined(tmp_path):
    with pymupdf.open(with_table(tmp_path / "t.pdf", 2)) as pdf:
        found = sheets.tables(pdf)
    assert len(found) == 1 and len(found[0][1]) == 24 + 3  # sin repetir el encabezado


def test_no_tables(tmp_path):
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "nada por aquí")
        pdf.save(tmp_path / "a.pdf")
    with pytest.raises(tasks.Problem, match="no_tables"):
        tasks.run("xls", [tmp_path / "a.pdf"], tmp_path / "out", OPTIONS)


@pytest.mark.parametrize("text, value", [("1,250.50", 1250.5), ("12,50", 12.5), ("1.234,50", 1234.5), ("-3", -3), ("007", None), ("12/05/2026", None), ("45678912", 45678912), ("Lab 2", None), ("", None), ("00123456789012", None)])
def test_numbers(text, value):
    assert sheets.number(text) == value


def test_never_opens_results_with_itself(tmp_path, monkeypatch):
    """Sin Word instalado, Windows abría el .docx con Convertigato."""
    written = []
    monkeypatch.setattr(shell, "remove", lambda refresh=True: None)
    monkeypatch.setattr(shell, "changed", lambda: None)
    monkeypatch.setattr(shell, "write", lambda *a, **k: None)

    class Key:
        def __enter__(self): return self
        def __exit__(self, *_): return False
    monkeypatch.setattr(shell.winreg, "CreateKey", lambda root, path: written.append(path) or Key())
    monkeypatch.setattr(shell.winreg, "SetValueEx", lambda *a: None)
    shell.install({"lang": "es", "cat": "Michi"}, "x.ico")
    assert written and not any(kind in path for path in written for kind in ("docx", "pptx", "xlsx", "heic"))
    assert shell.has_program(tmp_path) and shell.has_program("a.txt") and not shell.has_program("a.nadaconoceesto")


@pytest.mark.parametrize("text, value", [("ferias y\nadministradore\ns de lugares", "ferias y administradores de lugares"), ("reconocimient\no por sus", "reconocimiento por sus"), ("a futuro; no\ncomprometid\no", "a futuro; no comprometido"),
                                         ("Organizadores\nde ferias", "Organizadores de ferias"), ("integración\no web", "integración o web"), ("Usuario\nlocal", "Usuario local"), (None, "")])
def test_words_cut_by_the_column(text, value):
    assert sheets.flat(text) == value
