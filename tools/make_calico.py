"""Dibuja los cuadros de la Calicó flotante. 1) crea calico.html  2) junta los PNG en web/calico.webp y calico.json.
Uso: python tools/make_calico.py html CARPETA  |  (capturas con tools/make_calico.mjs)  |  python tools/make_calico.py sheet CARPETA"""
import json
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).parents[1]
STATES = {"hello": 16, "idle": 48, "sleep": 24, "over": 12, "busy0": 6, "busy1": 6, "busy2": 6, "busy3": 6, "busy4": 6, "busy5": 6, "done": 24, "oops": 24, "love": 24}
SIZE, COLUMNS = 340, 15

PAGE = """<!doctype html><meta charset=utf-8><style>
:root{--orange:#f3a055;--coal:#403c45;--tail:#403c45;--blush:#ffab9c;--box:#dba76c;--box2:#c68f52;--box3:#a8743b;--leaf:#c6e0d3;--word:#3b74c4;--action:#b04c17}
@font-face{font-family:Fredoka;src:url(FONT);font-weight:300 700}
body{margin:0}svg{display:block;width:340px;height:340px}
#all{filter:drop-shadow(0 0 1px #fff) drop-shadow(2px 0 0 #fff) drop-shadow(-2px 0 0 #fff) drop-shadow(0 2px 0 #fff) drop-shadow(0 -2px 0 #fff) drop-shadow(0 2px 2px #1f3b3544)}
</style><svg viewBox="312 -36 256 256" id="svg"><g id="all">SCENE</g></svg>
<script>
const $=s=>document.querySelector(s),T=Math.PI*2,ease=x=>x<0?0:x>1?1:x*x*(3-2*x);
const set=(s,t)=>$(s).setAttribute('transform',t),op=(s,v)=>$(s).setAttribute('opacity',v);
function draw(state,f,n){const p=f/n;let y=0,tilt=0,box=0,boxy=0,tail=Math.sin(p*T*2)*7+3,eye=1,mode='open',mouth='smile',hands=1,paws=-1,zz=0,doubt=0,out=0,love=0;
 if(state=='hello'){y=112*(1-ease((p-.35)/.6))-9*Math.sin(Math.max(0,Math.min(1,(p-.7)/.3))*Math.PI);box=p<.4?Math.sin(p*T*5)*3:0;hands=p>.85?1:0}
 if(state=='idle'){y=1.6-1.6*Math.cos(p*T*2);eye=[20,22].includes(f)?.45:f==21?.08:1;tilt=f>=30&&f<44?4*Math.sin((f-30)/14*Math.PI):0}
 if(state=='sleep'){y=15+1.5*Math.sin(p*T);mode='shut';tail=-4+2*Math.sin(p*T);zz=1;tilt=-3}
 if(state=='over'){y=-6-4*Math.abs(Math.sin(p*T));mouth='open';tail=10*Math.sin(p*T*2);eye=1.12;hands=1}
 if(state.startsWith('busy')){y=84;hands=0;box=Math.sin(p*T)*2.4;boxy=-1.5*Math.abs(Math.cos(p*T));paws=+state[4]}
 if(state=='done'){y=-3-7*Math.abs(Math.sin(p*T*2));mode='happy';out=1;tail=10*Math.sin(p*T*2)}
 if(state=='oops'){tilt=9+1.5*Math.sin(p*T);mouth='frown';doubt=1;y=2+Math.sin(p*T)}
 if(state=='love'){y=3+.9*Math.sin(p*T*8);tilt=5*Math.sin(p*T);mode='happy';tail=9*Math.sin(p*T);love=1}
 set('.cat',`translate(0 ${y})`);set('.hd',`rotate(${tilt} 440 128)`);set('.boxg',`rotate(${box} 440 212) translate(0 ${boxy})`);set('.tailc',`rotate(${tail} 515 130)`);
 set('.eyes',`translate(0 ${90*(1-eye)}) scale(1 ${eye})`);op('.eyes',mode=='open'?1:0);op('#shut',mode=='shut'?1:0);op('#happy',mode=='happy'?1:0);
 op('.smile',mouth=='smile'?1:0);op('.frown',mouth=='frown'?1:0);op('#open',mouth=='open'?1:0);op('.hands',hands);op('.doubt',doubt);op('#paper',out);
 set('#paper',`translate(${354} ${66-3*Math.sin(p*T*2)}) rotate(-8)`);
 [...document.querySelectorAll('#paws g')].forEach((g,i)=>{g.setAttribute('opacity',paws<0?0:i<paws?1:.28);});
 [...document.querySelectorAll('#zz text')].forEach((z,i)=>{const q=(p+i/3)%1;z.setAttribute('transform',`translate(${494+q*26} ${70-q*52}) scale(${.55+q*.55})`);z.setAttribute('opacity',zz*Math.sin(q*Math.PI))});
 [...document.querySelectorAll('#love path')].forEach((h,i)=>{const q=(p+i/4)%1,x=[384,500,410,478][i];h.setAttribute('transform',`translate(${x+7*Math.sin(q*T)} ${58-q*62}) scale(${.7+q*.5})`);h.setAttribute('opacity',love*Math.min(1,Math.sin(q*Math.PI)*1.6))});
}
</script>"""


def html(folder):
    page = (ROOT / "web" / "index.html").read_text("utf-8")
    paw = re.search(r'<symbol id="paw".*?</symbol>', page, re.S)[0]
    scene = re.search(r'(<g class="boxg">.*?)</svg>', page[page.index('id="scene"'):], re.S)[1]
    # Lo que solo usa la ventana.
    scene = re.sub(r'<g class="glad".*?</g>|<path class="wow".*?/>|<path class="heart".*?/>|<g transform="[^"]*"><g class="party">.*?</g></g>', '', scene, flags=re.S)
    scene = scene.replace('<path class="frown"', '<path id="open" d="M432.500 105h15q0 11-7.500 11t-7.500-11z" fill="#a5423a" stroke="#26313a" stroke-width="2.200" stroke-linejoin="round"/><path class="frown"')
    dark = 'fill="none" stroke="#26313a" stroke-width="3.400" stroke-linecap="round"'
    scene = scene.replace('<ellipse cx="404" cy="104"', f'<path id="shut" d="M413 90q7 6 14 0M453 90q7 6 14 0" {dark}/><path id="happy" d="M412.500 93q7.500-10 15 0M452.500 93q7.500-10 15 0" {dark}/><ellipse cx="404" cy="104"', 1)
    scene = re.sub(r'<text class="doubt" x="\d+" y="\d+"', '<text class="doubt" x="352" y="62"', scene)
    paper = ('<g id="paper"><path d="M-26 0h38l14 14v44h-52z" fill="#fff" stroke="var(--leaf)" stroke-width="2.500" stroke-linejoin="round"/><path d="M12 0v14h14" fill="none" stroke="var(--leaf)" stroke-width="2.500"/>'
             '<path d="M-13 33l9 9 17-19" fill="none" stroke="#1d8a63" stroke-width="6.500" stroke-linecap="round" stroke-linejoin="round"/></g>')
    paws = '<g id="paws" fill="#b04c17">' + "".join(
        f'<g transform="translate({x} {y}) rotate({r}) scale(1.150)"><use href="#paw" x="-12" y="-12" width="24" height="24"/></g>'
        for x, y, r in ((364, 86, -24), (400, 66, -12), (440, 59, 0), (480, 66, 12), (516, 86, 24))) + "</g>"
    zz = '<g id="zz" fill="#3f7f97" font-family="Fredoka" font-weight="600" font-size="34"><text>z</text><text>z</text><text>z</text></g>'
    love = '<g id="love" fill="#e5637c">' + '<path d="M0 9C-16-2-9-13 0-6 9-13 16-2 0 9z"/>' * 4 + "</g>"
    scene = f'<svg width="0" height="0">{paw}</svg>{scene}{paper}{paws}{zz}{love}'
    Path(folder, "calico.html").write_text(PAGE.replace("FONT", (ROOT / "web/fonts/Fredoka.ttf").as_uri()).replace("SCENE", scene), "utf-8")
    Path(folder, "calico-states.json").write_text(json.dumps(STATES))


def icons(folder):
    """Las figuras del globito, todas en una tira (solo cuenta su transparencia)."""
    page = (ROOT / "web" / "index.html").read_text("utf-8")
    names = {name: name[2:] for name in re.findall(r'<symbol id="([ti]-\w+)"', page)}
    drawings = "".join(f'<svg width="96" height="96"><use href="#{full}"/></svg>' for full in names)
    symbols = "".join(re.findall(r'<symbol id="[ti]-.*?</symbol>', page, re.S))
    style = "body{margin:0;display:flex;width:max-content}svg{fill:none;stroke:#000;stroke-linecap:round;stroke-linejoin:round;stroke-width:2.2}"
    wide = "".join(f'svg:nth-of-type({n}){{stroke-width:2.8}}' for n, full in enumerate(names, 2) if full[0] == "t")
    Path(folder, "icons.html").write_text(f'<!doctype html><meta charset=utf-8><style>{style}{wide}</style><svg width="0" height="0">{symbols}</svg>{drawings}', "utf-8")
    (ROOT / "web" / "icons.json").write_text(json.dumps({"size": 96, "names": list(names.values())}))


def sheet(folder):
    total = sum(STATES.values())
    page = Image.new("RGBA", (COLUMNS * SIZE, -(-total // COLUMNS) * SIZE))
    where, n = {}, 0
    for state, count in STATES.items():
        where[state] = [n, count]
        for f in range(count):
            page.paste(Image.open(Path(folder, f"{state}-{f}.png")).convert("RGBA"), (n % COLUMNS * SIZE, n // COLUMNS * SIZE))
            n += 1
    Image.open(Path(folder, "icons.png")).convert("RGBA").save(ROOT / "web" / "icons.webp", lossless=True)
    page.save(ROOT / "web" / "calico.webp", quality=92, method=4)
    (ROOT / "web" / "calico.json").write_text(json.dumps({"size": SIZE, "columns": COLUMNS, "states": where}))


if sys.argv[1] == "html":
    html(sys.argv[2])
    icons(sys.argv[2])
else:
    sheet(sys.argv[2])
