"""PDF -> DOCX editable: reconstruye parrafos, no posiciones."""
import re,io,sys,statistics as st
from collections import Counter
import pymupdf,docx
from docx.shared import Pt,RGBColor,Emu
from docx.oxml import OxmlElement as OE
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH as AL,WD_TAB_ALIGNMENT as TA,WD_TAB_LEADER as TL

FU={'arial':'Arial','arialmt':'Arial','helvetica':'Arial','timesnewroman':'Times New Roman','timesnewromanps':'Times New Roman','timesnewromanpsmt':'Times New Roman','times':'Times New Roman','couriernew':'Courier New','couriernewps':'Courier New','couriernewpsmt':'Courier New','calibri':'Calibri','calibrilight':'Calibri Light','cambria':'Cambria','consolas':'Consolas','verdana':'Verdana','tahoma':'Tahoma','georgia':'Georgia'}
def fuente(f):
    f=f.split('+')[-1];b=re.split(r'[-,]',f)[0];k=re.sub(r'[^a-z]','',b.lower())
    if k.startswith('helvetica') or 'math' in k or 'symbol' in k: return 'Arial'
    return FU.get(k) or re.sub(r'(?<=[a-z])(?=[A-Z])',' ',re.sub(r'(PS)?MT$','',b)) or 'Arial'
NAT={'Times New Roman':1.15,'Arial':1.15,'Calibri':1.22,'Cambria':1.17,'Courier New':1.133,'Consolas':1.17}
VI='●•▪■○◦➢➤✓❖\uf0b7\uf0a7\uf0d8\uf0fc'
MARK=re.compile(r'^\s*(?:([%s]|[-–—](?=\s))|((?:\d+\.)+\d*|\d{1,2}\)|\(?[a-zA-Z]\)|[a-z]\.|[ivx]{1,4}[.)])(?![.\d]))\s*(?=\S|$)'%VI)
class Run:
    __slots__='t f s b i c sup u link x0 x1 cx'.split()
    def __init__(r,**k):
        for a in r.__slots__: setattr(r,a,k.get(a))
    def est(r): return (r.f,r.s,r.b,r.i,r.c,r.sup,r.u,r.link)
class Line:
    def __init__(l,runs,y,box,pg): l.runs=runs;l.y=y;l.box=box;l.pg=pg
    @property
    def text(l): return ''.join(r.t for r in l.runs)
    @property
    def blank(l): return not l.text.strip()
    @property
    def x0(l): return next((r.x0 for r in l.runs if r.t.strip()),l.box[0])
    @property
    def x1(l): return max((r.x1 for r in l.runs if r.t.strip()),default=l.box[2])
    @property
    def size(l): return Counter({}) and 0 or max(((sum(len(q.t) for q in l.runs if q.s==r.s),r.s) for r in l.runs))[1]
    @property
    def bold(l): return all(r.b for r in l.runs if r.t.strip())
    @property
    def font(l): return l.runs[0].f
MONO=re.compile('courier|consolas|mono|menlo|cascadia|lucida console',re.I)
mono=lambda l:sum(len(r.t) for r in l.runs if MONO.search(r.f))>.5*len(l.text)
def solido(c): return c is not None and min(c)<.93

def lineas(pag,n,dib):
    links=[(pymupdf.Rect(k['from']),k['uri']) for k in pag.get_links() if k.get('uri')]
    sub=[]
    for d in dib:
        r=d['rect']
        if r.height<1.6 and r.width>3 and solido(d.get('color') or d.get('fill')): sub.append(r)
    fr=[]
    for b in pag.get_text('rawdict',flags=pymupdf.TEXTFLAGS_DICT&~pymupdf.TEXT_PRESERVE_IMAGES)['blocks']:
        for l in b.get('lines',[]):
            if abs(l['dir'][1])>.1: continue
            for s in l['spans']:
                ch=[c for c in s['chars'] if c['c'] not in '\u200b\xad\ufeff\u2060' and (ord(c['c'])>=32 or c['c']=='\t')];t=''.join(' ' if c['c']=='\xa0' else c['c'] for c in ch);cxs=[c['bbox'][0] for c in ch]
                if not t: continue
                if t.strip()=='o' and 'courier' in s['font'].lower() and s is l['spans'][0] and not(len(l['spans'])>1 and 'courier' in l['spans'][1]['font'].lower()) and not any('courier' in z['spans'][0]['font'].lower() and abs(z['bbox'][1]-l['bbox'][1])<3 and z is not l for q in [b] for z in q.get('lines',[]) if z.get('spans')): t=t.replace('o','○')
                x0,y0,x1,y1=s['bbox'];oy=s['origin'][1]
                lead=len(t)-len(t.lstrip());xl=x0
                if lead and t.strip(): x0=cxs[lead]
                xe=ch[len(t.rstrip())-1]['bbox'][2] if t.strip() else x1
                cx,cy=(x0+x1)/2,(y0+y1)/2
                u=any(q.x0<=cx<=q.x1 and -1.5<q.y0-oy<4 and q.x0>=b['bbox'][0]-3 and q.x1<=b['bbox'][2]+3 for q in sub)
                lk=next((u2 for q,u2 in links if q.contains((cx,cy))),None)
                f=s['flags'];nm=s['font'].lower()
                fr.append((oy,Run(t=t,f=fuente(s['font']),s=round(s['size']*2)/2,b=bool(f&16) or 'bold' in nm,i=bool(f&2) or 'italic' in nm or 'oblique' in nm,c=s['color'],sup=bool(f&1),u=u,link=lk,x0=x0,x1=xe,cx=cxs),s['bbox']))
    fr.sort(key=lambda q:q[0]);G=[]
    for oy,r,bb in fr:
        for g in G[-4:]:
            if abs(g[0]-oy)<(.45*r.s if r.sup or r.s<g[3]*.8 else 2.2): g[1].append(r);g[2].append(bb);break
        else: G.append([oy,[r],[bb],r.s])
    out=[]
    for oy,rs,bs,_ in G:
        rs.sort(key=lambda r:r.x0)
        if any(r.t.strip() for r in rs):
            while not rs[-1].t.strip(): rs[-2].t+=' ';rs.pop()
            while not rs[0].t.strip(): rs.pop(0)
            z=len(rs[0].t)-len(rs[0].t.lstrip());rs[0].t=rs[0].t[z:];rs[0].cx=rs[0].cx[z:]
        out.append(Line(rs,oy,(min(b[0] for b in bs),min(b[1] for b in bs),max(b[2] for b in bs),max(b[3] for b in bs)),n))
    return out

class Par:
    def __init__(p,l): p.ls=[l];p.salto=False;p.antes=0;p.mult=None;p.vacios=0
class Tab: pass
class Img: pass

def segs(l):
    """trozos separados por huecos grandes (tabulaciones); une los de texto justificado muy abierto"""
    S=[[l.runs[0]]];g=[]
    for a,b in zip(l.runs,l.runs[1:]):
        d=b.x0-a.x1
        if d>max(6,.9*l.size) or (d>5 and a.t.rstrip().endswith(':') and a.b and b.b and len(l.runs)<4) : S.append([b]);g.append(d)
        else: S[-1].append(b)
    m=MARK.match(''.join(r.t for r in S[0]))
    solo=m and m.end()>=len(''.join(r.t for r in S[0]).rstrip())
    h=g[1:] if solo else g
    if len(h)>=2 and max(h)-min(h)<3.5:
        S=([S[0]] if solo else [])+[[r for s in S[(1 if solo else 0):] for r in s]]
    return S
def toc(l,R):
    t=l.text.rstrip();S=segs(l)
    return bool(re.search(r'\S.*?(\.{4,}|…{2,}|_{4,})\s*[\divx]+$',t) or (len(S)>1 and re.fullmatch(r'[\divx]+',''.join(r.t for r in S[-1]).strip()) and l.x1>R-6))

def agrupa(items,L,RG,esp,RP={}):
    """items: Line/Tab/Img en orden -> parrafos"""
    out=[];cur=None
    for l in items:
        if not isinstance(l,Line): out.append(l);cur=None;continue
        if l.blank:
            out.append(l);cur=None;continue
        nuevo=True;R=RP.get(l.pg,RG)
        if cur:
            R=RP.get(cur.ls[-1].pg,RG)
            p=cur.ls[-1];f=cur.ls[0];m=MARK.match(l.text);pp=l.pg!=p.pg
            w=l.text.split()[0];an=sum(.5 for _ in w)*l.size if len(l.text.split())>1 else l.x1-l.x0
            tot=max(l.x1-l.x0,1);an=min(an,tot) if len(l.text.split())>1 else tot
            lleno=(R-p.x1)<an+.25*l.size+2
            dy=l.y-p.y
            paso=cur.ls[1].y-cur.ls[0].y if len(cur.ls)>1 and cur.ls[1].pg==cur.ls[0].pg else None
            okdy=pp or (abs(dy-paso)<.12*paso+.6 if paso else dy<2.75*l.size)
            tx=cur.tx
            if len(cur.ls)==1: okx=abs(l.x0-(tx or f.x0))<(9 if tx else 3) or (not tx and (l.x0<f.x0-3 or (3<l.x0-f.x0<60 and R-p.x1<40)))
            else: okx=abs(l.x0-cur.ls[1].x0)<3
            cen=lambda q:abs((q.x0+q.x1)/2-(L+R)/2)<4 and q.x0>L+12 and q.x1<R-6
            if cen(l) and cen(p) and not m: okx=True
            nuevo=mono(l) or mono(p) or getattr(l,'fondo',None)!=getattr(p,'fondo',None) or not(lleno and okdy and okx) or abs(l.size-p.size)>.6 or toc(p,R) or toc(l,R) or (p.bold and not l.bold and not l.runs[0].b) or (bool(m) and l.x0<(tx or 1e9)-3) or (bool(m) and abs(l.x0-f.x0)<2 and MARK.match(f.text)) or (len(segs(l))>1 and len(segs(p))>1 and len(cur.ls)>1)
        if nuevo:
            cur=Par(l);m=None if mono(l) else MARK.match(l.text);cur.fondo=getattr(l,'fondo',None);cur.caja=getattr(l,'caja',None);cur.raya=getattr(l,'raya',None);cur.cod=mono(l);cur.tx=None;cur.m=None
            if m and m.end()<len(l.text):
                n=0
                for r in l.runs:
                    if n<=m.end()<n+len(r.t): cur.tx=r.cx[m.end()-n] if r.cx and len(r.cx)==len(r.t) else r.x0+(r.x1-r.x0)*(m.end()-n)/max(len(r.t.rstrip()),1);break
                    n+=len(r.t)
                cur.m=m
            out.append(cur)
        else: cur.ls.append(l)
    return out

# ---------- escritura ----------
def el(tag,**k):
    e=OE(tag)
    for a,v in k.items(): e.set(qn('w:'+a),str(v))
    return e
class Doc:
    def __init__(s,base):
        s.d=docx.Document();s.nums={};s.ult={};s.base=base
        n=s.d.styles['Normal'];s.fu(n.element.get_or_add_rPr(),base[0]);n.font.size=Pt(base[1])
        n.paragraph_format.space_after=Pt(0);n.paragraph_format.space_before=Pt(0)
        s.d._body._element.remove(s.d.paragraphs[0]._p) if s.d.paragraphs else None
    def fu(s,rPr,f):
        x=rPr.find(qn('w:rFonts'))
        if x is None: x=OE('w:rFonts');rPr.insert(0,x)
        for a in list(x.attrib): del x.attrib[a]
        for a in('ascii','hAnsi','cs','eastAsia'): x.set(qn('w:'+a),f)
    def run(s,par,r,t,head=False):
        if not t: return
        q=par.add_run(t);f=q.font
        if r.f!=s.base[0] or head: s.fu(q._r.get_or_add_rPr(),r.f)
        if r.s!=s.base[1] or head: f.size=Pt(r.s)
        if r.b or head: f.bold=bool(r.b)
        if r.i or head: f.italic=bool(r.i)
        if r.u: f.underline=True
        if r.sup: f.superscript=True
        if r.c or head: f.color.rgb=RGBColor((r.c>>16)&255,(r.c>>8)&255,r.c&255)
        if r.link:
            rid=par.part.relate_to(r.link,docx.opc.constants.RELATIONSHIP_TYPE.HYPERLINK,is_external=True)
            h=OE('w:hyperlink');h.set(qn('r:id'),rid);q._r.addprevious(h);h.append(q._r)
    def num(s,m,left,hang,r0):
        N=s.d.part.numbering_part.element
        if m.group(1): key=('b',m.group(1));fmt,txt,val='bullet',m.group(1) if ord(m.group(1))<0xf000 else '•',1
        else:
            t=m.group(2);c=re.sub(r'[().]','',t)
            rom={'i':1,'ii':2,'iii':3,'iv':4,'v':5,'vi':6,'vii':7,'viii':8,'ix':9,'x':10,'xi':11,'xii':12}
            previo=any(k[0] in('lowerLetter','upperLetter') and u[1]==ord(c.lower())-97 for k,u in s.ult.items() if len(c)==1)
            fmt,val=('decimal',int(c)) if c.isdigit() else ('lowerRoman',rom[c]) if c in rom and not previo and (len(c)>1 or c=='i') else ('lowerRoman',rom.get(c,1)) if len(c)>1 else ('lowerLetter' if c.islower() else 'upperLetter',ord(c.lower())-96)
            txt=t.replace(c,'%1');key=(fmt,txt)
        key=key+(round(left/6),);u=s.ult.get(key)
        if u and (fmt=='bullet' or val==u[1]+1): s.ult[key]=(u[0],val);return u[0]
        i=900+len(N);a=el('w:abstractNum',abstractNumId=i);a.append(el('w:multiLevelType',val='singleLevel'))
        v=el('w:lvl',ilvl=0);v.append(el('w:start',val=val));v.append(el('w:numFmt',val=fmt));v.append(el('w:lvlText',val=txt));v.append(el('w:lvlJc',val='left'))
        pp=OE('w:pPr');pp.append(el('w:ind',left=round(left*20),hanging=round(hang*20)));v.append(pp)
        rp=OE('w:rPr');s.fu(rp,'Arial' if fmt=='bullet' else r0.f)
        if r0.b and fmt!='bullet': rp.append(OE('w:b'))
        rp.append(el('w:sz',val=int(r0.s*2)));v.append(rp)
        a.append(v);fn=N.find(qn('w:num'));fn.addprevious(a) if fn is not None else N.append(a)
        x=el('w:num',numId=i);x.append(el('w:abstractNumId',val=i));N.append(x);s.ult[key]=(i,val);return i
def trozos(p,esp):
    """runs del parrafo con espacios de union entre renglones"""
    R=[]
    for k,l in enumerate(p.ls):
        S=[l.runs] if p.cod else segs(l)
        for j,sg in enumerate(S):
            if j: R.append((sg[0],' ' if len(p.ls)>1 and k<len(p.ls)-1 and len(S)>2 and not(j==1 and re.search(r'[:.)]\s*$',S[0][-1].t)) else '\t'))
            for i,r in enumerate(sg):
                t=r.t
                if i and r.x0-sg[i-1].x1>.12*r.s and not sg[i-1].t.endswith(' ') and not t.startswith(' '): t=' '+t
                R.append((r,t))
        r,t=R[-1]
        if k<len(p.ls)-1:
            if not t.endswith(' '):
                if not esp and not re.search(r'https?://\S*$|\w-$',t): t+=' '
            R[-1]=(r,t)
        else: R[-1]=(r,t.rstrip())
    J=[]
    for r,t in R:
        if J and J[-1][0].est()==r.est(): J[-1][1]+=t
        else: J.append([r,t])
    for q in J if not p.cod else []: q[1]=re.sub(r'(?<=\S) {2,}(?=\S)',' ',q[1])
    return J
def pon(D,cont,p,L,R,cfg,tabla=False):
    f=p.ls[0];par=cont.add_paragraph();pf=par.paragraph_format;J=trozos(p,cfg['esp']);txt=''.join(t for _,t in J)
    n=len(p.ls);xs=p.ls[1].x0 if n>1 else None
    cen=not(p.m and p.tx and p.tx-f.x0>9) and all(abs((l.x0+l.x1)/2-(L+R)/2)<(4 if not tabla else 3) and l.x0>L+(12 if not tabla else 4) for l in p.ls) or (n>1 and all(abs((l.x0+l.x1)/2-(L+R)/2)<3 for l in p.ls) and p.ls[-1].x0>L+8 and not p.m)
    RG=R
    if not tabla: R=cfg['RP'].get(f.pg,R)
    if n>2 and not tabla:
        e=[l.x1 for l in p.ls[:-1]]
        if max(e)-min(e)<2.5 and max(e)<R-3: R=max(e)
    just=n>1 and all(l.x1>cfg['RP'].get(l.pg,R)-2.5 or l.x1>R-2.5 for l in p.ls[:-1]) and not tabla and (n>2 or cfg['just'])
    der=n==1 and f.x1>R-3 and f.x0>(L+R)/2+20 and not p.m
    istoc=not tabla and n==1 and toc(f,R)
    num=p.m and p.m.group(2);niv=len(re.findall(r'\d+',num)) if num and re.match(r'(\d+\.)+',num) else 0
    cod=p.cod
    if cod: cen=just=der=istoc=False
    head=not cod and not tabla and not istoc and n<=2 and f.bold and len(txt)<120 and (niv or f.size>cfg['size']+1 or (cen and txt.upper()==txt and len(txt)>5)) and not(f.pg==0 and cfg['np']>4)
    if head: par.style=D.d.styles['Heading %d'%min(niv or 1,6)]
    if istoc:
        ma=re.search(r'(\.{4,}|…{2,}|_{4,})',txt)
        a,b=(txt[:ma.start()],txt[ma.end():]) if ma else txt.rsplit('\t',1)
        pf.left_indent=Pt(max(f.x0-L,0));pf.tab_stops.add_tab_stop(Pt(R-L),TA.RIGHT,TL.DOTS if ma else TL.SPACES)
        a=re.sub(r'\t',' ',a);r0=J[0][0];D.run(par,r0,a.rstrip()+'\t'+b.strip())
    else:
        ind=0;fi=0
        if cen: pf.alignment=AL.CENTER
        elif der: pf.alignment=AL.RIGHT
        else:
            if just or (n==1 and False): pf.alignment=AL.JUSTIFY
            left=getattr(f,'izq',f.x0) if cod else xs if n>1 else (p.tx if p.m and p.tx else f.x0)
            if n==1 and not cod and not p.fondo and not p.m and not tabla and not head and any(abs(f.x0-a)<2 for a in cfg['fi']): left=cfg['fi'][min(cfg['fi'],key=lambda a:abs(a-f.x0))]
            ind,fi=left-L,0 if cod or (p.fondo and not p.m and n>1) else f.x0-left
            pf.left_indent=Pt(round(ind,1)) if abs(ind)>1 else Pt(0)
            if RG-R>3 and n>1: pf.right_indent=Pt(round(RG-R,1))
            if abs(fi)>1: pf.first_line_indent=Pt(round(fi,1))
        if p.m and not cen and fi<-1:
            k=len(txt[:p.m.end()].replace('\t','')) if False else None
            resto=p.m.group(0).strip();q=len(txt)-len(txt.lstrip());corta=q+len(resto)
            lista=(p.m.group(1) or not niv or niv==1) and not head
            J2=[];c=corta
            for r,t in J:
                if c>=len(t): c-=len(t);continue
                J2.append([r,t[c:]]);c=0
            while J2 and not J2[0][1].strip(): J2.pop(0)
            if J2: J2[0][1]=J2[0][1].lstrip()
            if lista:
                pp=par._p.get_or_add_pPr();np=OE('w:numPr');np.append(el('w:ilvl',val=0));np.append(el('w:numId',val=D.num(p.m,left-L,-fi,J[0][0])))
                pp.insert(1 if pp.find(qn('w:pStyle')) is not None else 0,np)
            else:
                D.run(par,J[0][0],resto+'\t',head)
            J=J2
        elif '\t' in txt:
            xt=[s[0].x0 for l in p.ls for s in segs(l)[1:]]
            S=segs(f)
            for i,x in enumerate(xt[:6]):
                ult=i==len(xt)-1 and n==1 and f.x1>R-4
                pf.tab_stops.add_tab_stop(Pt(round((R if ult else x)-L,1)),TA.RIGHT if ult else TA.LEFT)
        for r,t in J: D.run(par,r,t,head)
    nat=NAT.get(f.font,1.17)*f.size
    if p.mult: pf.line_spacing=p.mult
    else: pf.line_spacing=1.0
    if p.antes>1: pf.space_before=Pt(round(p.antes*2)/2)
    elif head: pf.space_before=Pt(0)
    if head: pf.keep_with_next=True;pf.space_after=Pt(0)
    if getattr(p,'desp',0)>1: pf.space_after=Pt(round(p.desp))
    if p.salto: pf.page_break_before=True
    if p.fondo and not tabla:
        par._p.get_or_add_pPr().append(el('w:shd',val='clear',color='auto',fill=p.fondo))
        if p.caja and not p.m and not cen: pf.right_indent=Pt(max(0,round(R-p.caja.x1)))
    if p.raya and not tabla:
        pb=OE('w:pBdr');pb.append(el('w:bottom',val='single',sz=4,space=2,color=hx(p.raya)));par._p.get_or_add_pPr().append(pb)
    return par
def natl(l): return NAT.get(l.font,1.17)*l.size
def espacios(seq,cfg,tabla=False,top=None):
    """interlineado y espacio entre parrafos, medido entre lineas base"""
    for p in seq:
        if isinstance(p,Par):
            d=[b.y-a.y for a,b in zip(p.ls,p.ls[1:]) if a.pg==b.pg]
            p.mult=round(st.median(d)/natl(p.ls[0])*20)/20 if d else None
            if p.mult: p.mult=max(.8,p.mult)
    prev=None;tb=None
    for p in seq:
        if isinstance(p,Par): a=p.ls[0]
        elif isinstance(p,Line): a=p
        else:
            if prev is not None:
                z=prev.ls[-1] if isinstance(prev,Par) else prev
                if z.pg==p.pg:
                    g=p.box.y0-(z.y-.8*z.size);m=getattr(prev,'mult',None) or 1.0
                    if not getattr(prev,'mult',None) and cfg['mult']*natl(z)<=g+2: m=prev.mult=cfg['mult']
                    prev.desp=min(24,max(0,g-m*natl(z)))
                else: prev.desp=6;prev.mult=getattr(prev,'mult',None) or 1.0
            prev=None;tb=p;continue
        if prev is None and tb is not None and tb.pg==a.pg and isinstance(p,Par): p.antes=min(40,max(0,a.y-.8*a.size-tb.box.y1))
        if prev is not None:
            z=prev.ls[-1] if isinstance(prev,Par) else prev
            if z.pg==a.pg:
                g=(a.y-.8*a.size)-(z.y-.8*z.size);m=getattr(prev,'mult',None)
                if not m:
                    b=cfg['mult'];m=b if abs(g-b*natl(z))<2 else 1.0
                    m2=g/natl(z)
                    if isinstance(prev,Line) and .8<m2<=2.6: m=round(m2*20)/20
                    elif m2<1: m=max(.8,round(m2*20)/20)
                    prev.mult=m
                p.antes=max(0,g-m*natl(z))
        prev=p

def tablas(pag,dib,Lp):
    T=[]
    for t in pag.find_tables().tables:
        bb=pymupdf.Rect(t.bbox)
        if t.col_count<2 and (t.row_count<1 or bb.height<14): continue
        if bb.width<40 or bb.height<10: continue
        o=Tab();o.box=bb;o.rows=[r.cells for r in t.rows]
        xs=sorted({round(c[k]) for r in o.rows for c in r if c for k in(0,2)});X=[]
        for x in xs:
            if not X or x-X[-1]>4: X.append(x)
        o.X=X;o.nx=len(X)-1;o.pg=pag.number
        cv=ch=chi=None
        for d in dib:
            r=d['rect'];c=d.get('color') if d['type']!='f' else d.get('fill')
            for r,c in ([(r,c)]):
                if not r.intersects(bb+(-2,-2,2,2)) and not (r.width<2 or r.height<2): continue
                if not solido(c): continue
                dentro=bb.x0-3<=r.x0 and r.x1<=bb.x1+3 and bb.y0-3<=r.y0 and r.y1<=bb.y1+3
                if not dentro: continue
                if r.width<2.2 and r.height>5: cv=c
                elif r.height<2.2 and r.width>5:
                    ch=c
                    if bb.y0+5<r.y0<bb.y1-5: chi=c
                elif d['type']!='f': cv=ch=chi=c
        o.b=(cv,ch,chi);o.fills=[(pymupdf.Rect(d['rect']),d['fill']) for d in dib if d.get('fill') and solido(d['fill']) or d.get('fill') and min(d['fill'])<.985 and d['rect'].height>6]
        o.fills=[(r,c) for r,c in o.fills if r.width>8 and r.height>6 and r.intersects(bb) and r.width<bb.width+12]
        if not(cv or ch or chi or o.fills): continue
        T.append(o)
    return T
hx=lambda c:'%02X%02X%02X'%tuple(round(v*255) for v in c)

def convierte(src,dst,avance=lambda i,n:0):
    pdf=pymupdf.open(src);N=len(pdf);P=[]
    for i,g in enumerate(pdf):
        if g.rotation: g.remove_rotation()
        dib=[d for d in g.get_drawings() if not(d['type']=='f' and d['rect'].width>.95*g.rect.width and d['rect'].height>.95*g.rect.height)]
        P.append(dict(ls=lineas(g,i,dib),dib=dib,tb=tablas(g,dib,0),h=g.rect.height,w=g.rect.width));avance((i+1)*.75,N)
    # encabezado y pie repetidos
    H=P[min(1,N-1)]['h'];W=P[min(1,N-1)]['w'];norm=lambda l:(re.sub(r'\d+','#',re.sub(r'\s+',' ',l.text)).strip(),round(l.y/4))
    C=Counter()
    for p in P:
        for k in {norm(l) for l in p['ls'] if l.y<.13*H or l.y>.9*H}: C[k]+=1
    rep=lambda l:N>2 and (l.y<.13*H or l.y>.9*H) and max(C[(norm(l)[0],norm(l)[1]+d)] for d in(-1,0,1))>=max(3,.4*N) 
    HF=[]
    if sum(not l.blank and not rep(l) for p in P for l in p['ls'])<N: C.clear()  # casi todo se repite: es contenido
    for p in P:
        a=[l for l in p['ls'] if rep(l)];tb=[t.box for t in p['tb']]
        a=[l for l in a if not any(t.contains((l.x0,l.y-2)) for t in tb)]
        ry=[l.y for l in a if l.y<.2*H and not l.blank]
        a=[l for l in a if not l.blank or l.y>.9*H or (ry and l.y<min(ry)+60)]
        p['hf']=a;s=set(map(id,a));p['ls']=[l for l in p['ls'] if id(l) not in s];HF+=a
    # imagenes
    for i,p in enumerate(P):
        g=pdf[i];p['im']=[];A=g.rect.width*g.rect.height
        cand=[pymupdf.Rect(m['bbox'])&g.rect for m in g.get_image_info()]
        otros=[d for d in p['dib'] if not any((t.box+(-4,-4,4,4)).contains(d['rect']) for t in p['tb'])]
        curv=[d for d in otros if sum(q[0]=='c' or (q[0]=='l' and abs(q[1].x-q[2].x)>2 and abs(q[1].y-q[2].y)>2) for q in d['items'])>0]
        if curv:
            for r in g.cluster_drawings(drawings=otros,x_tolerance=8,y_tolerance=8):
                if r.width>40 and r.height>30 and sum(r.contains(d['rect']) for d in curv)>=2 and r.get_area()<.7*A: cand.append(r)
        cand=[r for r in cand if r.width>6 and r.height>6 and not(r.get_area()>.85*A and sum(len(l.text) for l in p['ls'])>40)]
        J=[]
        for r in sorted(cand,key=lambda r:-r.get_area()):
            if not any(q.contains(r) or (q&r).get_area()>.6*r.get_area() for q in J): J.append(r)
        for r in J:
            if N>2 and r.y1<.13*H and i and any(abs(r.x0-q.x0)<2 and abs(r.y0-q.y0)<2 for k in(i-1,(i+1)%N) for q in [pymupdf.Rect(m['bbox']) for m in pdf[k].get_image_info()]): p.setdefault('him',[]).append(r);continue
            o=Img();o.box=r;o.pg=i;z=min(3.2,max(1.5,2000/max(r.width,1)));o.png=g.get_pixmap(clip=r,matrix=pymupdf.Matrix(z,z)).tobytes('png');p['im'].append(o)
            p['ls']=[l for l in p['ls'] if not r.contains(((l.x0+l.x1)/2,l.y-2))]
    # cuadros de color, rayas bajo titulos y portada dibujada
    for i,p in enumerate(P):
        fs=[(pymupdf.Rect(d['rect']),d['fill']) for d in p['dib'] if d.get('fill') and min(d['fill'])<.985 and d['rect'].width>60 and d['rect'].height>5 and d['rect'].get_area()<.8*W*H]
        ry=[(d['rect'],d.get('color') or d.get('fill')) for d in p['dib'] if d['rect'].height<2 and d['rect'].width>.5*W and solido(d.get('color') or d.get('fill'))]
        for l in p['ls']:
            if any(t.box.contains(((l.x0+l.x1)/2,l.y-2)) for t in p['tb']): continue
            q=next(((r,c) for r,c in reversed(fs) if r.contains((l.x0+1,l.y-2))),None)
            if q: l.caja,l.fondo=q[0],hx(q[1])
            if not l.blank and l.bold:
                k=next((c for r,c in ry if 0<r.y0-l.y<12 and r.x0<l.x0+5 and r.width>1.15*(l.x1-l.x0)),None)
                if k: l.raya=k
    # codigo: el texto se rehace por columnas para no perder la sangria
    for p in P:
        cod=[l for l in p['ls'] if not l.blank and mono(l) and not any(t.box.contains(((l.x0+l.x1)/2,l.y-2)) for t in p['tb'])]
        g=[]
        for l in cod:
            if g and l.y-g[-1][-1].y<3.2*l.size and getattr(l,'fondo',0)==getattr(g[-1][-1],'fondo',0): g[-1].append(l)
            else: g.append([l])
        for b in g:
            iz=min(l.x0 for l in b)
            for l in b:
                w=.6001*l.size;n=0
                for q in l.runs:
                    o=''
                    for c,x in zip(q.t,q.cx):
                        if c==' ': continue
                        k=round((x-iz)/w)
                        if k>n: o+=' '*(k-n);n=k
                        o+=c;n+=1
                    q.t=o
                l.runs=[q for q in l.runs if q.t];l.izq=iz
    portada=None
    if N>1 and sum(len(l.text) for l in P[0]['ls'])<400:
        g=pdf[0];px=g.get_pixmap(dpi=20,colorspace=pymupdf.csGRAY);osc=sum(v<235 for v in px.samples)/len(px.samples)
        if osc>.25: portada=g.get_pixmap(dpi=170).tobytes('jpeg',jpg_quality=90);P[0].update(ls=[],tb=[],im=[],hf=[])
    # margenes
    T=[l for p in P for l in p['ls'] if not l.blank and not any(t.box.contains(((l.x0+l.x1)/2,l.y-2)) for t in p['tb'])]
    if not T and not any(p['im'] for p in P): raise ValueError('empty')
    cx=Counter(round(l.x1) for l in T) if T else Counter({W-72:1});mx=max(cx);tope=[x for x in cx if cx[x]+cx[x-1]+cx[x+1]>=max(3,.06*len(T))]
    R=max(tope) if tope else mx
    if mx-R>25 and sum(c for x,c in cx.items() if x>R+4)>3: R=mx
    ju=sum(cx[round(R)+k] for k in(-1,0,1))
    if ju<.12*len(T): R=max(mx,W-min((l.x0 for l in T),default=72))
    R=min(max(R,W*.6),W-15);X0=Counter(round(l.x0) for l in T) or Counter({72:1});L=min([x for x in X0 if X0[x]+X0[x+1]+X0[x-1]>=max(2,.02*len(T))] or [min(X0)])
    for l in [q for p in P for q in p['ls'] if q.blank]: L=min(L,l.x0) if l.x0>40 else L
    tops=[min([l.box[1] for l in p['ls'] if not l.blank]+[t.box.y0 for t in p['tb']]+[o.box.y0 for o in p['im']],default=99) for p in P];bots=[max([l.box[3] for l in p['ls'] if not l.blank]+[t.box.y1 for t in p['tb']]+[o.box.y1 for o in p['im']],default=H/2) for p in P]
    top=st.median_low(sorted(tops)[:max(1,N//2)]);bot=max(bots)
    sz=Counter();fo=Counter()
    for l in T:
        for r in l.runs if not mono(l) else []: sz[r.s]+=len(r.t);fo[r.f]+=len(r.t)
    base=(fo.most_common(1)[0][0] if fo else 'Arial',sz.most_common(1)[0][0] if sz else 11)
    esp=sum(l.text.endswith(' ') for l in T)>.5*len(T)
    # flujo
    F=[]
    for p in P:
        fuera=[l for l in p['ls'] if not any((t.box+(-1,-1,1,1)).contains(((l.x0+l.x1)/2,l.y-2)) for t in p['tb'])]
        for t in p['tb']: t.ls=[l for l in p['ls'] if t.box.contains(((l.x0+l.x1)/2,l.y-2))];t.raw=p
        it=sorted(fuera+p['tb']+p['im'],key=lambda q:q.box[1])
        while it and isinstance(it[-1],Line) and it[-1].blank: it.pop()
        while it and isinstance(it[0],Line) and it[0].blank and p is not P[0]: it.pop(0)
        F.append(it)
    RP={}
    for i in range(N):
        c=Counter(round(l.x1) for l in F[i] if isinstance(l,Line) and not l.blank);z=[x for x in c if c[x]+c[x-1]+c[x+1]>=3]
        if z and max(z)<R-3 and max(c)<R-3 and sum(c[max(z)+k] for k in(-1,0,1))>=.35*sum(c.values()): RP[i]=max(z)
    S=agrupa([x for it in F for x in it],L,R,esp,RP)
    ps=[p for p in S if isinstance(p,Par)]
    big=[p for p in ps if len(p.ls)>2]
    just=sum(all(l.x1>RP.get(l.pg,R)-2.5 for l in p.ls[:-1]) for p in big)>.5*len(big) if big else False
    mu=[st.median(d)/natl(p.ls[0]) for p in ps if (d:=[b.y-a.y for a,b in zip(p.ls,p.ls[1:]) if a.pg==b.pg])]
    fi={}
    for p in ps:
        if len(p.ls)>1 and not p.m and not p.fondo and p.ls[0].x0-p.ls[1].x0>5: fi[p.ls[0].x0]=p.ls[1].x0
    cfg=dict(RP=RP,esp=esp,just=just,mult=round(st.median(mu)*20)/20 if mu else 1.15,size=base[1],fi=fi,np=N)
    espacios(S,cfg)
    def prim(x): return x.ls[0] if isinstance(x,Par) else x
    def ulti(x): return x.ls[-1] if isinstance(x,Par) else x
    for a,b in zip(S,S[1:]):
        if prim(b).pg!=ulti(a).pg:
            hb=(ulti(b).box[3]-prim(b).box[1]) if ulti(b).pg==prim(b).pg else 40
            if isinstance(b,Tab): hb=60
            if bot-ulti(a).box[3]>max(48,min(hb,300)*1.15+30): b.salto=True
    # aire que se perdio al cambiar de pagina
    cl=lambda p:(p.ls[0].size,p.ls[0].bold,bool(p.m),round(p.ls[0].x0/3));A={};ant=None;blanco=0
    for x in S:
        if isinstance(x,Line): blanco+=natl(x)*(getattr(x,'mult',None) or 1);continue
        if isinstance(x,Par):
            if isinstance(ant,Par) and ant.ls[-1].pg==x.ls[0].pg: A.setdefault(cl(x),[]).append(x.antes+blanco)
            elif isinstance(ant,Par) and not x.salto: x.pend=True
        ant=x;blanco=0
    for x in S:
        if getattr(x,'pend',0): x.antes=min(40,st.median(A[cl(x)]) if cl(x) in A else 0)
    # ---- docx
    D=Doc(base);d=D.d;s=d.sections[0];s.page_width=Pt(W);s.page_height=Pt(H);s.left_margin=Pt(L);s.right_margin=Pt(max(W-R-.6,10));s.top_margin=Pt(max(top,20));s.bottom_margin=Pt(max(18,min(H-bot-10,90)));s.gutter=0
    encab(D,s,P,HF,L,R,H,W,cfg,pdf)
    k=0
    if portada: ponportada(D,portada,W,H);S and setattr(S[0],'salto',True)
    while k<len(S):
        x=S[k]
        if k%20==0: avance(N*(.78+.2*k/len(S)),N)
        if isinstance(x,Par): pon(D,d,x,L,R,cfg)
        elif isinstance(x,Line):
            q=d.add_paragraph();q.paragraph_format.line_spacing=x.mult if getattr(x,'mult',None) else 1.0
            if getattr(x,'fondo',None): q._p.get_or_add_pPr().append(el('w:shd',val='clear',color='auto',fill=x.fondo));q.paragraph_format.left_indent=Pt(max(0,round(x.caja.x0-L+(0 if x.x0-x.caja.x0<3 else x.x0-x.caja.x0),1)));q.paragraph_format.right_indent=Pt(max(0,round(R-x.caja.x1)))
            z=OE('w:rPr');q._p.get_or_add_pPr().append(z);z.append(el('w:sz',val=int(x.size*2)))
        elif isinstance(x,Img):
            q=d.add_paragraph();G=[x]
            while k+1<len(S) and isinstance(S[k+1],Img) and S[k+1].pg==x.pg and S[k+1].box.y0<x.box.y1-10: k+=1;G.append(S[k])
            G.sort(key=lambda o:o.box.x0);tw=sum(o.box.width for o in G);e=min(1,(R-L)/tw)
            for o in G: q.add_run().add_picture(io.BytesIO(o.png),width=Pt(o.box.width*e))
            a,b=G[0].box.x0,max(o.box.x1 for o in G)
            if abs((a+b)/2-(L+R)/2)<14: q.alignment=AL.CENTER
            else: q.paragraph_format.left_indent=Pt(max(0,min(a-L,R-L-tw*e)))
            if getattr(x,'salto',0): q.paragraph_format.page_break_before=True
        else:
            G=[x]
            while k+1<len(S) and isinstance(S[k+1],Tab) and S[k+1].pg==G[-1].pg+1 and S[k+1].nx==x.nx and all(abs(a-b)<4 for a,b in zip(S[k+1].X,x.X)): k+=1;G.append(S[k])
            if getattr(x,'salto',0): q=d.add_paragraph();q.paragraph_format.page_break_before=True;q.paragraph_format.line_spacing=Pt(1)
            tabla(D,d,G,L,R,cfg)
            if k+1<len(S) and isinstance(S[k+1],Tab): d.add_paragraph()
        k+=1
    ordena(d)
    c=OE('w:compat');c.append(el('w:compatSetting',name='compatibilityMode',uri='http://schemas.microsoft.com/office/word',val=15));st_=d.settings.element
    v=st_.find(qn('w:compat'))
    if v is not None: st_.replace(v,c)
    else: st_.append(c)
    d.save(dst);return dict(paginas=N,L=L,R=R,top=top,bot=bot,base=base,cfg={k:v for k,v in cfg.items() if k not in('fi','RP')})
ORD='pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens spacing ind contextualSpacing jc outlineLvl rPr'.split()
def ordena(d):
    for pp in d.element.body.iter(qn('w:pPr')): pp[:]=sorted(pp,key=lambda e:ORD.index(e.tag.split('}')[1]) if e.tag.split('}')[1] in ORD else 16)
def ponportada(D,img,W,H):
    q=D.d.add_paragraph();q.add_run().add_picture(io.BytesIO(img),width=Pt(W),height=Pt(H));i=q._p.find('.//'+qn('wp:inline'));i.tag=qn('wp:anchor')
    for k,v in dict(simplePos=0,relativeHeight=1,behindDoc=1,locked=0,layoutInCell=1,allowOverlap=1).items(): i.set(k,str(v))
    sp=OE('wp:simplePos');sp.set('x','0');sp.set('y','0');L=[sp]
    for a in 'HV':
        e=OE('wp:position'+a);e.set('relativeFrom','page');o=OE('wp:posOffset');o.text='0';e.append(o);L.append(e)
    for e in reversed(L): i.insert(0,e)
    ext=i.find(qn('wp:extent'));ext.addnext(OE('wp:wrapNone'))
def campo(D,par,r):
    for t,v in(('b','begin'),('i','PAGE'),('s','separate'),('t','1'),('e','end')):
        q=par.add_run();D.fu(q._r.get_or_add_rPr(),r.f);q.font.size=Pt(r.s)
        if t=='i': e=OE('w:instrText');e.text=v
        elif t=='t': e=OE('w:t');e.text=v
        else: e=el('w:fldChar',fldCharType=v)
        q._r.append(e)
def encab(D,s,P,HF,L,R,H,W,cfg,pdf):
    con=[i for i,p in enumerate(P) if any(not l.blank for l in p['hf'])]
    if not con: return
    if 0 not in con: s.different_first_page_header_footer=True
    m=con[len(con)//2];ls=[l for l in P[m]['hf'] if not l.blank]
    for zona,cond in((s.header,lambda l:l.y<H/2),(s.footer,lambda l:l.y>=H/2)):
        zona.is_linked_to_previous=False;Z=[l for l in ls if cond(l)];par=zona.paragraphs[0];par.style=D.d.styles['Normal']
        if zona is s.header:
            for r in P[m].get('him',[]):
                par.add_run().add_picture(io.BytesIO(pdf[m].get_pixmap(clip=r,dpi=220).tobytes('png')),width=Pt(r.width));par.paragraph_format.left_indent=Pt(r.x0-L)
                if Z: par=zona.add_paragraph()
                s.header_distance=Pt(max(r.y0,10))
        if not Z: continue
        if zona is s.header and not P[m].get('him'): s.header_distance=Pt(max(Z[0].box[1],10))
        if zona is s.footer: s.footer_distance=Pt(max(H-Z[-1].box[3],10))
        for j,l in enumerate(Z):
            if j: par=zona.add_paragraph()
            t=l.text.strip();r=l.runs[0]
            g=re.search(r'\d+$',t);off=None
            if g:
                v=[(int(q.group())-i) for i,p in enumerate(P) for o in p['hf'] if abs(o.y-l.y)<5 and (q:=re.search(r'\d+$',o.text.strip()))]
                if v and Counter(v).most_common(1)[0][1]>=.7*len(v): off=Counter(v).most_common(1)[0][0]
            tr=re.split(r' {4,}',t[:g.start()] if off is not None else t)
            if len(tr)>1 and tr[1]: par.paragraph_format.tab_stops.add_tab_stop(Pt(R-L),TA.RIGHT)
            elif abs((l.x0+l.x1)/2-(L+R)/2)<6 or abs((l.x0+l.x1)/2-W/2)<6: par.alignment=AL.CENTER
            elif l.x1>R-8 and l.x0>W/2: par.alignment=AL.RIGHT
            D.run(par,r,'\t'.join(x.strip() if len(tr)>1 else x for x in tr))
            if off is not None:
                campo(D,par,r);q=s._sectPr.find(qn('w:pgNumType'))
                if q is None and off!=1: q=el('w:pgNumType',start=off);s._sectPr.append(q)
            ray=next((d for d in P[m]['dib'] if d['rect'].height<2 and d['rect'].width>.5*(R-L) and 0<d['rect'].y0-l.y<22),None) if j==len(Z)-1 and zona is s.header else None
            if ray:
                pb=OE('w:pBdr');c=ray.get('color') or ray.get('fill') or(0,0,0);pb.append(el('w:bottom',val='single',sz=6,space=4,color=hx(c)));pp=par._p.get_or_add_pPr();ref=pp.find(qn('w:tabs'));(ref.addprevious(pb) if ref is not None else pp.insert(1,pb))
def tabla(D,d,G,L,R,cfg):
    x=G[0];F=[]
    tx=lambda g,r:tuple(re.sub(r'\s+','',''.join(l.text for l in g.ls if c and c[1]<=l.y-2<=c[3] and c[0]<=(l.x0+l.x1)/2<=c[2])) for c in r)
    for n,g in enumerate(G):
        # renglones que caen en varias celdas se separan por celda
        nl=[]
        for l in g.ls:
            pr={}
            RR=[]
            for r in l.runs:
                q=0;c=r.cx or []
                if len(c)==len(r.t):
                    for X in g.X[1:-1]:
                        j=next((j for j in range(q+1,len(c)) if c[j]>=X-1 and r.t[j]!=' '),None)
                        if j and r.t[j-1]==' ' and r.x0<X-2:
                            fin=max((h for h in range(q,j) if r.t[h]!=' '),default=q)
                            a=Run(**{k:getattr(r,k) for k in Run.__slots__});a.t=r.t[q:j];a.x0=c[q];a.x1=c[min(fin+1,len(c)-1)];a.cx=c[q:j]
                            if a.t.strip(): RR.append(a)
                            q=j
                if q: a=Run(**{k:getattr(r,k) for k in Run.__slots__});a.t=r.t[q:];a.x0=c[q];a.cx=c[q:];RR.append(a)
                else: RR.append(r)
            for r in RR:
                k=max([i for i,X in enumerate(g.X[:-1]) if r.x0>=X-2] or [0]);pr.setdefault(k,[]).append(r)
            nl+=[Line(v,l.y,(min(r.x0 for r in v),l.box[1],max(r.x1 for r in v),l.box[3]),l.pg) for v in pr.values()]
        g.ls=nl
        rr=g.rows
        if n and rr and tx(g,rr[0])==tx(x,x.rows[0]) and any(tx(g,rr[0])): rr=rr[1:]
        F+=[(g,r) for r in rr]
    T=d.add_table(rows=len(F),cols=x.nx);T.autofit=False;tp=T._tbl.tblPr
    tp.append(el('w:tblInd',w=round((x.X[0]-L)*20),type='dxa'));lay=tp.find(qn('w:tblLayout'));
    B=OE('w:tblBorders');cv,ch,chi=x.b
    for a,c in(('top',ch),('left',cv),('bottom',ch),('right',cv),('insideH',chi),('insideV',cv)):
        B.append(el('w:'+a,val='single',sz=6,space=0,color=hx(c)) if c else el('w:'+a,val='nil'))
    tp.append(B);ws=[b-a for a,b in zip(x.X,x.X[1:])]
    orden=['tblStyle','tblW','jc','tblInd','tblBorders','tblLayout','tblCellMar','tblLook'];tp[:]=sorted(tp,key=lambda e:orden.index(e.tag.split('}')[1]) if e.tag.split('}')[1] in orden else 9)
    for c,w in zip(T.columns,ws): c.width=Pt(w)
    idx=lambda g,v:min(range(len(g.X)),key=lambda i:abs(g.X[i]-v))
    for i,(g,cs) in enumerate(F):
        if i==0 and len(F)>2: T.rows[0]._tr.get_or_add_trPr().append(OE('w:tblHeader'))
        T.rows[i]._tr.get_or_add_trPr().insert(0,OE('w:cantSplit'))
        for w,c in zip(ws,T.rows[i].cells): c.width=Pt(w)
        for c in cs:
            if not c: continue
            a,b=idx(g,c[0]),idx(g,c[2])-1
            if b<a: continue
            fin=i
            while fin+1<len(F) and F[fin+1][0] is g and c[3]>max((q[1] for q in F[fin+1][1] if q),default=1e9)+4: fin+=1
            cel=T.cell(i,a)
            if (fin,b)!=(i,a): cel=cel.merge(T.cell(fin,b))
            ls=[l for l in g.ls if c[1]-1<=l.y-2<=c[3]+1 and c[0]-2<=(l.x0+l.x1)/2<=c[2]+2 and not l.blank]
            fd=next((f for r,f in sorted(g.fills,key=lambda q:q[0].get_area()) if r.contains(((c[0]+c[2])/2,(c[1]+c[3])/2))),None)
            tc=cel._tc.get_or_add_tcPr()
            if fd: tc.append(el('w:shd',val='clear',color='auto',fill=hx(fd)))
            if not ls: continue
            pad=max(2,min(l.x0 for l in ls)-c[0]);pad=min(pad,8);ls.sort(key=lambda l:l.y);A=agrupa(ls,c[0]+pad,c[2]-pad,cfg['esp']);espacios(A,cfg,True)
            v=cel.paragraphs[0]._p;alto=c[3]-c[1];ar=ls[0].box[1]-c[1];ab=c[3]-ls[-1].box[3]
            m=OE('w:tcMar')
            for n_,q in(('top',min(max(ar,0),8) if ar<14 else 3),('left',pad),('bottom',min(max(ab,0),8) if ab<14 else 3),('right',min(pad,6))): m.append(el('w:'+n_,w=round(q*20),type='dxa'))
            tc.append(m)
            if ar>9 and abs(ar-ab)<8: tc.append(el('w:vAlign',val='center'))
            for q in A: pon(D,cel,q,c[0]+pad,c[2]-pad,cfg,True)
            v.getparent().remove(v)
if __name__=='__main__': print(convierte(sys.argv[1],sys.argv[2]))
