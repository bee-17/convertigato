"""Las recetas: varios pasos seguidos."""
import json
import time

import pymupdf
import pytest
from PIL import Image

from convertigato import recipes, settings, tasks
from convertigato.jobs import Queue

OPTIONS = {"lang": "es", "dpi": 150, "image": "png", "zip": "medium"}
LAB = recipes.defaults("es")[0]


def paper(path, count, word="hoja"):
    with pymupdf.open() as pdf:
        for number in range(count):
            pdf.new_page().insert_text((72, 100), f"{word} {number}")
        pdf.save(path)
    return path


def test_hand_in_lab(tmp_path):
    a, b, stages = paper(tmp_path / "a.pdf", 2, "uno"), paper(tmp_path / "b.pdf", 1, "dos"), []
    Image.new("RGB", (300, 200), "green").save(tmp_path / "f.png")
    path, note, grade = tasks.run("recipe", [a, tmp_path / "f.png", b], tmp_path / "out", {**OPTIONS, "recipe": LAB, "stage": stages.append})
    with pymupdf.open(path) as pdf:
        assert [page.get_text().split() for page in pdf] == [["uno", "0"], ["uno", "1", "1"], ["2"], ["dos", "0", "3"]]
    assert path.name == "a - Entregar lab.pdf" and stages == ["join", "zip", "number"] and grade["pages"] == 4 and note is None
    assert [file.name for file in (tmp_path / "out").iterdir()] == [path.name]


def test_everything_at_once_with_a_name(tmp_path):
    full = recipes.clean({"name": "Todo", "zip": "strong", "number": {"count": "of"}, "stamp": {"text": "COPIA"}, "lock": True})
    path, *_ = tasks.run("recipe", [paper(tmp_path / "a.pdf", 2)], tmp_path / "out", {**OPTIONS, "recipe": full, "name": " Lab 05: Ana/Pérez.pdf ", "key": "gato"})
    assert path.name == "Lab 05 Ana Pérez.pdf"
    with pymupdf.open(path) as pdf:
        assert pdf.needs_pass and pdf.authenticate("gato") and "1 de 2" in pdf[0].get_text() and pdf[0].get_images()
    with pytest.raises(tasks.Problem, match="no_key"):
        tasks.run("recipe", [tmp_path / "a.pdf"], tmp_path / "out", {**OPTIONS, "recipe": full})


def test_clean():
    assert recipes.clean({"name": " "}) is None and recipes.clean({"name": "x"}) is None and recipes.clean("x") is None
    assert recipes.clean({"name": "x", "stamp": {"text": " "}}) is None
    ok = recipes.clean({"name": "x" * 50, "id": "../mal", "zip": "raro", "number": {"place": "luna"}, "otra": 1})
    assert len(ok["name"]) == 24 and ok["id"] != "../mal" and ok["zip"] is None and ok["number"]["place"] == "bottom" and "otra" not in ok
    assert recipes.clean(LAB) == LAB and len(recipes.clean_all([{**LAB, "id": str(n)} for n in range(9)])) == 6
    assert recipes.file_name("con") == "con_" and recipes.file_name("...") == ""


def test_settings_keep_them(tmp_path):
    path = tmp_path / "settings.json"
    values = settings.load(path)
    assert [one["id"] for one in values["recipes"]] == ["lab", "draft"]
    values["recipes"] = [LAB]
    settings.save(values, path)
    assert settings.load(path)["recipes"] == [LAB]
    path.write_text(json.dumps({"recipes": []}), "utf-8")
    assert settings.load(path)["recipes"] == []
    path.write_text(json.dumps({"lang": "en"}), "utf-8")
    assert settings.load(path)["recipes"][0]["name"] == "Hand in lab"


@pytest.mark.parametrize("join, count", [(True, 1), (False, 2)])
def test_queue_joins_only_if_the_recipe_says_so(tmp_path, join, count):
    queue = Queue()
    ids = queue.add([paper(tmp_path / "a.pdf", 1), paper(tmp_path / "b.pdf", 1)])
    queue.start("recipe", lambda source: tmp_path / "out", {**OPTIONS, "recipe": {**LAB, "join": join}}, ids)
    end = time.time() + 8
    while any(job.status != "done" for job in queue.jobs()) and time.time() < end:
        time.sleep(.02)
    assert [job.status for job in queue.jobs()] == ["done"] * count and len(list((tmp_path / "out").iterdir())) == count


def test_sample_shows_number_and_stamp(tmp_path):
    what = {**LAB, "stamp": {"text": "COPIA", "look": "diagonal", "strength": "strong"}}
    image, real = tasks.sample("recipe", paper(tmp_path / "a.pdf", 3), {"recipe": what})
    plain, _ = tasks.sample("recipe", tmp_path / "a.pdf", {"recipe": {**what, "number": None, "stamp": None}})
    assert real and image.tobytes() != plain.tobytes()
