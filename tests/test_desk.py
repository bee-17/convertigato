"""La mesa de páginas y la firma."""
import io

import pymupdf
import pytest
from PIL import Image, ImageDraw

from convertigato import signature, tasks

OPTIONS = {"lang": "es", "dpi": 150, "image": "png"}


def paper(path, count, word="hoja", turn=0):
    with pymupdf.open() as pdf:
        for number in range(count):
            page = pdf.new_page()
            page.insert_text((72, 100), f"{word} {number}")
            page.set_rotation(turn)
        pdf.set_toc([[1, f"cap {n}", n + 1] for n in range(count)])
        pdf.save(path)
    return path


def ink(size=(200, 100)):
    """Mitad izquierda roja, mitad derecha azul: así se nota si queda al revés."""
    image = Image.new("RGBA", size, "red")
    ImageDraw.Draw(image).rectangle((size[0] // 2, 0, *size), fill="blue")
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def test_reorder_turn_and_remove(tmp_path):
    source = paper(tmp_path / "a.pdf", 4)
    before = source.read_bytes()
    path, *_ = tasks.run("desk", [source], tmp_path / "out", {**OPTIONS, "order": [(source, 2, 0), (source, 0, 90)]})
    with pymupdf.open(path) as pdf:
        assert [page.get_text().strip() for page in pdf] == ["hoja 2", "hoja 0"] and [page.rotation for page in pdf] == [0, 90]
        assert len(pdf.get_toc()) == 2
    assert path.name == "a - ordenado.pdf" and source.read_bytes() == before


def test_turn_adds_to_the_turn_it_had(tmp_path):
    source = paper(tmp_path / "a.pdf", 1, turn=270)
    with pymupdf.open(tasks.run("desk", [source], tmp_path / "out", {**OPTIONS, "order": [(source, 0, 180)]})[0]) as pdf:
        assert pdf[0].rotation == 90


def test_mix_files_and_photos(tmp_path):
    a, b = paper(tmp_path / "a.pdf", 2, "uno"), paper(tmp_path / "b.pdf", 2, "dos")
    Image.new("RGB", (300, 200), "green").save(tmp_path / "f.png")
    order = [(b, 1, 0), (tmp_path / "f.png", 0, 90), (a, 0, 0), (b, 0, 0), (a, 0, 0)]
    with pymupdf.open(tasks.run("desk", [a, b, tmp_path / "f.png"], tmp_path / "out", {**OPTIONS, "order": order})[0]) as pdf:
        assert [page.get_text().strip() for page in pdf] == ["dos 1", "", "uno 0", "dos 0", "uno 0"] and pdf[1].rotation == 90


def test_empty_desk(tmp_path):
    with pytest.raises(tasks.Problem, match="no_order"):
        tasks.run("desk", [paper(tmp_path / "a.pdf", 1)], tmp_path / "out", OPTIONS)


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_signature_lands_upright_where_it_was_put(tmp_path, turn):
    source, box = paper(tmp_path / "a.pdf", 2, turn=turn), [.5, .7, .8, .8]
    path, *_ = tasks.run("sign", [source], tmp_path / "out", {**OPTIONS, "signature": ink((300, 100)), "marks": [{"page": 1, "box": box}]})
    with pymupdf.open(path) as pdf:
        assert not pdf[0].get_image_info()
        shot = pdf[1].get_pixmap()
        image = Image.frombytes("RGB", (shot.width, shot.height), shot.samples)
    y, middle = round(.75 * image.height), .65 * image.width
    assert image.getpixel((round(middle - 12), y))[0] > 200 and image.getpixel((round(middle + 12), y))[2] > 200
    assert image.getpixel((round(.45 * image.width), y)) == (255, 255, 255)


def test_sign_a_photo(tmp_path):
    Image.new("RGB", (400, 400), "white").save(tmp_path / "carta.jpg")
    path, *_ = tasks.run("sign", [tmp_path / "carta.jpg"], tmp_path / "out", {**OPTIONS, "signature": ink(), "marks": [{"page": 0, "box": [.5, .5, 1, .75]}]})
    with Image.open(path) as image:
        assert path.name == "carta - firmado.jpg" and image.getpixel((250, 250))[0] > 200 and image.getpixel((380, 250))[2] > 200 and image.getpixel((50, 50))[1] > 240


def test_signature_from_a_photo_with_shadow():
    photo = Image.linear_gradient("L").resize((900, 600)).point(lambda n: 130 + n // 3).convert("RGB")
    ImageDraw.Draw(photo).line([(300, 350), (380, 230), (430, 380), (600, 260)], fill=(30, 40, 90), width=9)
    found = signature.from_photo(photo)
    assert 290 < found.width < 340 and 140 < found.height < 180
    alpha = found.getchannel("A")
    assert alpha.getpixel((2, 2)) == 0 and alpha.getextrema()[1] == 255 and sum(alpha.histogram()[1:]) < .25 * found.width * found.height
    assert signature.from_photo(Image.new("RGB", (500, 300), "white")) is None


def test_transparent_corners_look_white(tmp_path):
    from convertigato import privacy
    Image.new("RGBA", (50, 50), (0, 0, 0, 0)).save(tmp_path / "a.png")
    assert privacy.Paper(tmp_path / "a.png").image(0).getpixel((5, 5)) == (255, 255, 255)
