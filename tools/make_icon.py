"""El icono: Calicó asomada a su caja; en tamaños chicos, solo su cara.
Uso: python tools/make_icon.py html CARPETA | node tools/make_icon.mjs CARPETA | python tools/make_icon.py ico CARPETA"""
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).parents[1]
BIG, SMALL = (256, 128, 96, 64, 48), (40, 32, 24, 20, 16)

if sys.argv[1] == "html":
    page = (ROOT / "web" / "index.html").read_text("utf-8")
    paw = re.search(r'<symbol id="paw".*?</symbol>', page, re.S)[0]
    head = re.search(r'<g class="hd">.*?\n   </g>', page[page.index('id="scene"'):], re.S)[0]
    head = re.sub(r'<g class="glad".*?</g>|<path class="(?:wow|frown)".*?/>', "", head, flags=re.S)
    style = "<style>:root{--orange:#f5a04e;--coal:#3f3b45;--blush:#ff9f92}body{margin:0}svg{display:block;width:1024px;height:1024px}</style>"
    defs = f'''<defs>{paw}<linearGradient id="bg" x2="0" y2="1"><stop stop-color="#b9f0d8"/><stop offset="1" stop-color="#58b996"/></linearGradient>
<linearGradient id="bx" x2="0" y2="1"><stop stop-color="#e6b57c"/><stop offset="1" stop-color="#cb8f51"/></linearGradient><clipPath id="tile"><rect x="6" y="6" width="244" height="244" rx="58"/></clipPath>
<filter id="sh" x="-30%" y="-30%" width="160%" height="160%"><feDropShadow dy="2.500" stdDeviation="3" flood-color="#0d3b2c" flood-opacity=".38"/></filter></defs>'''
    big = f'''<svg viewBox="0 0 256 256">{defs}<g clip-path="url(#tile)"><path d="M0 0h256v256H0z" fill="url(#bg)"/>
<circle cx="128" cy="118" r="104" fill="#fff" opacity=".2"/><circle cx="128" cy="118" r="78" fill="#fff" opacity=".17"/>
<path d="M0 188l34-28h188l34 28z" fill="#86592c"/>
<g transform="translate(128 118) scale(1.720) translate(-440 -83)"><path d="M392 150q0-46 48-46t48 46z" fill="#fff"/><g filter="url(#sh)">{head}</g></g>
<path d="M0 184h256v72H0z" fill="url(#bx)"/><path d="M0 184h256v13H0z" fill="#c1874a"/><path d="M0 184h256v3H0z" fill="#f0c794"/>
<g fill="#99642f" transform="translate(105 202) scale(1.900)"><use href="#paw" width="24" height="24"/></g>
<g fill="#fff" filter="url(#sh)"><rect x="50" y="166" width="46" height="37" rx="18"/><rect x="160" y="166" width="46" height="37" rx="18"/></g>
<path d="M66 194v-8M80 194v-8M176 194v-8M190 194v-8" stroke="#dccfc4" stroke-width="3" stroke-linecap="round"/></g>
<rect x="8" y="8" width="240" height="240" rx="56" fill="none" stroke="#fff" stroke-width="4" opacity=".45"/></svg>'''
    small = f'''<svg viewBox="0 0 256 256">{defs}<rect x="2" y="2" width="252" height="252" rx="56" fill="#62c09d"/>
<g transform="translate(128 140) scale(2.160) translate(-440 -83)">{head.replace('ry="8" fill="#26313a"', 'ry="10" fill="#26313a"').replace('rx="6.500"', 'rx="8"')}</g></svg>'''
    for name, drawing in (("big", big), ("small", small)):
        Path(sys.argv[2], f"icon-{name}.html").write_text(f"<!doctype html><meta charset=utf-8>{style}{drawing}", "utf-8")
else:
    big, small = (Image.open(Path(sys.argv[2], f"icon-{name}.png")).convert("RGBA") for name in ("big", "small"))
    images = [big.resize((n, n), Image.LANCZOS) for n in BIG] + [small.resize((n, n), Image.LANCZOS) for n in SMALL]
    images[0].save(ROOT / "web" / "icon.ico", sizes=[image.size for image in images], append_images=images[1:])
    big.resize((512, 512), Image.LANCZOS).save(ROOT / "web" / "icon.png")
