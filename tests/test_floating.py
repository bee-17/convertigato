from types import SimpleNamespace as Job

from convertigato import bubble, floating, settings, tasks


def test_choices():
    assert floating.choices(["pdf"]) == ["word", "text", "ppt", "xls", "img", "zip", "cut", "desk", "number", "stamp", "sign", "lock", "hide"]
    assert floating.choices(["pdf", "pdf"]) == ["word", "text", "ppt", "xls", "img", "zip", "join", "desk", "number", "stamp", "lock"]
    assert floating.choices(["png"]) == ["word", "text", "pdf", "scan", "bare", "ppt", "img", "desk", "stamp", "sign", "hide"]
    assert floating.choices(["png", "jpg"]) == ["word", "text", "pdf", "scan", "bare", "ppt", "img", "desk", "stamp"]
    assert floating.choices(["pdf", "png"]) == ["word", "text", "ppt", "img", "join", "desk", "stamp"]


def test_mood():
    seen, a, b = {}, Job(id=1, status="waiting", progress=0), Job(id=2, status="working", progress=.5)
    assert floating.mood([a], seen, 0) == ("idle", 0, None)
    assert floating.mood([a, b], seen, 0) == ("busy", .5, None)
    b.status = "done"
    assert floating.mood([a, b], seen, 10) == ("done", 0, b)
    assert floating.mood([a, b], seen, 10 + floating.PROUD) == ("idle", 0, b)  # descansa, pero recuerda el resultado
    a.status = "error"
    assert floating.mood([a, b], seen, 30)[0] == "oops"
    assert floating.mood([], seen, 31) == ("idle", 0, None) and not seen


def test_frames_are_premultiplied():
    frames = floating.load_frames(64)
    assert set(floating.SPEED) - {"busy"} <= set(frames) and all(f"busy{n}" in frames for n in range(6))
    pixels = frames["idle"][0]
    assert len(pixels) == 64 * 64 * 4 and pixels[3] == 0
    assert all(max(pixels[n:n + 3]) <= pixels[n + 3] for n in range(0, len(pixels), 4))


def test_spot(tmp_path):
    path = tmp_path / "s.json"
    for text, spot in (('{"spot": [5, -9], "floating": true}', [5, -9]), ('{"spot": ["a", 1]}', []), ('{"spot": [1]}', [])):
        path.write_text(text, "utf-8")
        assert settings.load(path)["spot"] == spot


def test_bubble_can_draw_every_option():
    painter = bubble.Painter(1)
    for lang, texts in floating.TEXTS.items():
        items = [bubble.Item("tile", name, texts[name], None, note=texts["why"][name]) for name in tasks.ACCEPTS]
        items += [bubble.Item("row", name, "x", None) for name in ("x", "files", "app", "moon", "power", "open", "show")]
        assert all(painter.font(14.5, 500).getlength(texts[name]) < 120 for name in tasks.ACCEPTS)  # caben en su botón
        for hot in (None, 0):
            assert painter.draw(texts["what"].format("captura.png"), "", items, hot, 150, False, False).width > bubble.WIDTH


def test_no_repeated_text_keys():
    """Una clave repetida en un diccionario pisa a la otra sin avisar."""
    import ast
    from pathlib import Path
    for file in Path(floating.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text("utf-8"))):
            if isinstance(node, ast.Dict):
                keys = [key.value for key in node.keys if isinstance(key, ast.Constant)]
                assert len(keys) == len(set(keys)), f"{file.name}:{node.lineno}"


def test_office_offers_pdf_first():
    assert floating.choices(["docx"]) == ["pdf", "img", "text", "xls", "number", "stamp", "lock"]
    assert floating.choices(["xlsx", "docx"])[:2] == ["pdf", "join"]
    assert floating.choices(["docx", "pdf"])[0] == "join"


def test_favorite_needs_a_clear_winner():
    assert floating.favorite(["docx"], {"office": {"pdf": 3, "img": 1}}) == "pdf"
    assert floating.favorite(["docx"], {"office": {"pdf": 2}}) is None
    assert floating.favorite(["docx"], {"office": {"pdf": 4, "img": 4}}) is None
    assert floating.favorite(["docx", "png"], {"office": {"pdf": 9}, "image": {"pdf": 9}}) is None


def test_settings_keep_only_good_counts(tmp_path):
    (tmp_path / "s.json").write_text('{"used": {"pdf": {"word": 4, "img": "x"}, "office": 3}}')
    assert settings.load(tmp_path / "s.json")["used"] == {"pdf": {"word": 4}}


def test_petting_needs_strokes_on_the_head():
    calico = floating.Floating(None)
    for x in (.3, .4, .5, .6, .7):  # solo pasó por ahí
        calico._pet(x, .4)
    assert not calico._loved
    for x in (.6, .5, .4, .3, .4, .5, .6):
        calico._pet(x, .9)  # en la caja no cuenta
    assert not calico._loved
    for x in (.6, .5, .4, .3, .4, .5, .6):
        calico._pet(x, .4)
    assert calico._loved


def test_wide_option_takes_the_row():
    items = [bubble.Item("tile", name, "x", None, wide=name == "pdf") for name in ("pdf", "img", "text")]
    bubble.arrange(items, 0)
    assert items[0].box[2] - items[0].box[0] > 200 and items[1].box[1] == items[2].box[1] > items[0].box[3]


def test_copied_screenshot_and_files(tmp_path):
    import clr
    clr.AddReference("System.Windows.Forms")
    clr.AddReference("System.Drawing")
    from System import Array, String
    from System.Drawing import Bitmap
    from System.Windows.Forms import DataObject
    from PIL import Image
    from convertigato import clip
    shot, files = DataObject("Bitmap", Bitmap(40, 30)), DataObject("FileDrop", Array[String](["C:/a.pdf"]))
    assert (clip.waiting(shot), clip.waiting(files), clip.waiting(DataObject("Text", "hola"))) == ("image", "files", None)
    path, = clip.take(shot, tmp_path)
    with Image.open(path) as image:
        assert image.size == (40, 30)
    assert clip.take(files, tmp_path) == ["C:/a.pdf"]
