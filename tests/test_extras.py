import docx
import pymupdf
import pytest
from PIL import Image

from convertigato import ocr, privacy, report, tasks

TEXT = ["El presente laboratorio explica cómo configurar", "un proyecto con base de datos y pruebas.", "Contacto: ana.perez@correo.com", "Celular 987 654 321 y DNI 45678912", "Responsable: Ana Pérez, sección B"]
OPTIONS = {"lang": "es", "dpi": 150, "image": "png"}


@pytest.fixture
def paper(tmp_path):
    with pymupdf.open() as pdf:
        for _ in range(2):
            page = pdf.new_page()
            for n, line in enumerate(TEXT):
                page.insert_text((72, 100 + n * 22), line, fontsize=13)
        pdf.set_metadata({"author": "Ana Pérez"})
        pdf.save(tmp_path / "lab.pdf")
    return tmp_path / "lab.pdf"


@pytest.fixture
def scan(paper, tmp_path):
    with pymupdf.open(paper) as pdf, pymupdf.open() as photos:
        for page in pdf:
            photos.new_page().insert_image(page.rect, pixmap=page.get_pixmap(dpi=180))
        pdf[0].get_pixmap(dpi=180).save(tmp_path / "foto.png")
        photos.save(tmp_path / "escaneado.pdf")
    return tmp_path / "escaneado.pdf"


def words(path):
    return " ".join(p.text for p in docx.Document(path).paragraphs)


def test_scan_and_photo_become_word(scan, tmp_path):
    for source in (scan, tmp_path / "foto.png"):
        path, note, grade = tasks.run("word", [source], tmp_path / "out", OPTIONS)
        assert note == "read" and "configurar un proyecto" in words(path)
        assert grade["review"][0] == [1, "read"] and grade["score"] is None


@pytest.mark.parametrize("turn", [90, 180, 270, 4])
def test_sideways_photo(scan, tmp_path, turn):
    with Image.open(tmp_path / "foto.png") as image:
        image.rotate(turn, expand=True, fillcolor="white").save(tmp_path / "echada.png")
    path, *_ = tasks.run("text", [tmp_path / "echada.png"], tmp_path / "out", OPTIONS)
    assert "base de datos" in path.read_text("utf-8")


def test_text_from_pdf(paper, tmp_path):
    path, note, _ = tasks.run("text", [paper], tmp_path / "out", OPTIONS)
    assert note is None and path.read_text("utf-8").count("Ana Pérez") == 2


def test_report(paper, tmp_path):
    path, _, grade = tasks.run("word", [paper], tmp_path / "out", OPTIONS)
    assert grade["score"] == 100 and grade["review"] == []
    other = docx.Document()
    other.add_paragraph(" ".join(TEXT[:2]))
    other.save(tmp_path / "corto.docx")
    grade = report.compare(paper, tmp_path / "corto.docx")
    assert grade["score"] < 70 and [page for page, _ in grade["review"]] == [1, 2]


def find(path, terms=("ana perez",)):
    desk = privacy.Paper(path)
    try:
        return desk.find(terms, list(privacy.PATTERNS))
    finally:
        desk.close()


def test_hide_erases_text(paper, tmp_path):
    spots = find(paper)
    assert len(spots) == 8 and {"ana.perez@correo.com", "987 654 321", "45678912", "Ana Pérez,"} == {spot["text"] for spot in spots}
    path, *_ = tasks.run("hide", [paper], tmp_path / "out", {**OPTIONS, "spots": spots})
    with pymupdf.open(path) as pdf:
        text = "".join(page.get_text() for page in pdf)
        assert not pdf.metadata["author"]
    assert not any(secret in text for secret in ("Pérez", "987", "45678912", "correo.com")) and "Celular" in text and "sección B" in text
    assert "Pérez".encode("utf-16-be") not in path.read_bytes()


def test_hide_erases_pixels(scan, tmp_path):
    for source in (scan, tmp_path / "foto.png"):
        spots = find(source)
        assert len(spots) >= 4
        path, *_ = tasks.run("hide", [source], tmp_path / "out", {**OPTIONS, "spots": spots})
        left = tasks.run("text", [path], tmp_path / "out", OPTIONS)[0].read_text("utf-8")
        assert "45678912" not in left and "correo.com" not in left and "laboratorio" in left
        if source == scan:  # también en la foto que va dentro del PDF, sin el parche
            with pymupdf.open(path) as pdf:
                inside = pymupdf.Pixmap(pdf, pdf[0].get_images()[0][0])
                image = Image.frombytes("RGB", (inside.width, inside.height), pymupdf.Pixmap(pymupdf.csRGB, inside).samples if inside.n != 3 else inside.samples)
                assert "45678912" not in " ".join(word.text for word in ocr.recognize(image.convert("L"), "es")[0])


def test_hide_on_turned_page(paper, tmp_path):
    with pymupdf.open(paper) as pdf:
        pdf[0].set_rotation(90)
        pdf.save(tmp_path / "girado.pdf")
    path, *_ = tasks.run("hide", [tmp_path / "girado.pdf"], tmp_path / "out", {**OPTIONS, "spots": find(tmp_path / "girado.pdf")})
    with pymupdf.open(path) as pdf:
        assert "45678912" not in pdf[0].get_text() and "Celular" in pdf[0].get_text()


def test_hide_needs_marks(paper, tmp_path):
    with pytest.raises(tasks.Problem, match="no_spots"):
        tasks.run("hide", [paper], tmp_path / "out", {**OPTIONS, "spots": []})


@pytest.mark.parametrize("text,kind", [("https://a.com/answer/987654321", "phone"), ("folio 987654321-2", "dni"), ("https://a.com/45678912", "dni")])
def test_links_are_not_personal_data(text, kind):
    assert not privacy.PATTERNS[kind].search(text)
