"""Word, PowerPoint y Excel a PDF. Las que convierten de verdad necesitan el paquete (CONVERTIGATO_OFFICE o la carpeta de la app)."""
import zipfile

import docx
import pymupdf
import pytest
from lxml import etree
from PIL import Image

from convertigato import api, office, tasks

try:
    office.program()
    READY = True
except office.Missing:
    READY = False
real = pytest.mark.skipif(not READY, reason="sin paquete de Office")
SHEET = '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">{}<sheetData><row r="1"><c r="{}1"><v>1</v></c></row></sheetData>{}</worksheet>'


def setup_of(data):
    root = etree.fromstring(data)
    return root.find(office.MAIN + "pageSetup"), root


def word(path, text="Hola Calicó, ñandú"):
    document = docx.Document()
    document.add_paragraph(text)
    document.save(path)
    return path


def test_wide_sheet_turns_and_fits():
    setup, _ = setup_of(office.fit_sheet(SHEET.format("", "N", "").encode()))
    assert (setup.get("orientation"), setup.get("fitToWidth"), setup.get("fitToHeight")) == ("landscape", "1", "0")
    setup, _ = setup_of(office.fit_sheet(SHEET.format("", "C", "").encode()))
    assert setup.get("orientation") is None
    setup, _ = setup_of(office.fit_sheet(SHEET.format("", "BZ", "").encode()))
    assert int(setup.get("fitToWidth")) > 1


def test_sheet_keeps_what_its_author_chose():
    mine = SHEET.format("", "N", '<pageSetup scale="60"/>').encode()
    assert office.fit_sheet(mine) == mine


def test_page_setup_goes_before_drawing():
    _, root = setup_of(office.fit_sheet(SHEET.format("", "B", "<pageMargins/><drawing/>").encode()))
    assert [etree.QName(child).localname for child in root] == ["sheetPr", "sheetData", "pageMargins", "pageSetup", "drawing"]


def test_csv_accents_and_separator(tmp_path):
    file = tmp_path / "a.csv"
    file.write_bytes("Nombre;Ciudad\nMaría;Áncash\n".encode("cp1252"))
    assert office.csv_filter(file) == "--infilter=CSV:59,34,1,1"
    file.write_bytes("Nombre,Ciudad\nMaría,Áncash\n".encode())
    assert office.csv_filter(file) == "--infilter=CSV:44,34,76,1"


def test_without_package(tmp_path, monkeypatch):
    def gone():
        raise office.Missing
    monkeypatch.setattr(office, "program", gone)
    with pytest.raises(tasks.Problem) as error:
        tasks.run("pdf", [word(tmp_path / "a.docx")], tmp_path, {}, lambda *_: None)
    assert "no_office" in str(error.value.args)


def test_locked_file(tmp_path, monkeypatch):
    monkeypatch.setattr(office, "program", lambda: None)
    (tmp_path / "a.docx").write_bytes(b"\xd0\xcf\x11\xe0" + b"0" * 600)
    with pytest.raises(tasks.Problem) as error:
        tasks.run("pdf", [tmp_path / "a.docx"], tmp_path, {}, lambda *_: None)
    assert "password" in str(error.value.args)


@real
def test_word_to_pdf(tmp_path):
    source = word(tmp_path / "Mi lab.docx")
    before = source.read_bytes()
    target, _, report = tasks.run("pdf", [source], tmp_path, {}, lambda *_: None)
    assert target.name == "Mi lab.pdf" and report["pages"] == 1 and source.read_bytes() == before
    with pymupdf.open(target) as pdf:
        assert "Hola Calicó, ñandú" in pdf[0].get_text()


@real
def test_join_word_photo_and_pdf(tmp_path):
    Image.new("RGB", (300, 200), "red").save(tmp_path / "foto.png")
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "tercero")
        pdf.save(tmp_path / "c.pdf")
    target, *_ = tasks.run("join", [word(tmp_path / "a.docx", "primero"), tmp_path / "foto.png", tmp_path / "c.pdf"], tmp_path, {}, lambda *_: None)
    with pymupdf.open(target) as pdf:
        assert len(pdf) == 3 and "primero" in pdf[0].get_text() and "tercero" in pdf[2].get_text()


@real
def test_cancel_leaves_nothing(tmp_path):
    class Stop(Exception):
        pass

    def step(*_):
        raise Stop
    source = word(tmp_path / "a.docx")
    with pytest.raises(Stop):
        tasks.run("pdf", [source], tmp_path, {}, step)
    assert list(tmp_path.iterdir()) == [source]


@real
def test_broken_file(tmp_path):
    with zipfile.ZipFile(tmp_path / "a.xlsx", "w") as book:
        book.writestr("nada.txt", "x")
    with pytest.raises(tasks.Problem):
        tasks.run("pdf", [tmp_path / "a.xlsx"], tmp_path, {}, lambda *_: None)


def test_file_picker_filter_is_valid():
    """pywebview rechaza algunos signos en el nombre y entonces el botón no abre nada."""
    from webview.util import parse_file_type
    assert "*.docx" in parse_file_type(api.FILES)[1]


def test_office_travels_next_to_the_program(tmp_path, monkeypatch):
    file = tmp_path / "office" / "program" / "soffice.com"
    file.parent.mkdir(parents=True)
    file.touch()
    monkeypatch.delenv("CONVERTIGATO_OFFICE", raising=False)
    monkeypatch.setattr(office.sys, "executable", str(tmp_path / "Convertigato.exe"))
    assert office.program() == file
