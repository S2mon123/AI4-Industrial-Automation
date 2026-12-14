"""Vector sheet reconstruction in paper mm. Never execute PDF actions or attach a background."""
import math,hashlib,stat,re,json,csv,ctypes,os,uuid,tempfile
from pathlib import Path
from collections import Counter
from io import BytesIO
from core import Strict,Label,Pt,check,Field
from exchange import workspace

class Cell(Strict):
    model_config=dict(validate_default=True)
    lower:Pt
    upper:Pt
    text:Label
    rgb:str=Field(pattern='^[0-9A-Fa-f]{6}$')
    height:float=Field(gt=0,le=50)
    factor:float=Field(1,ge=.1,le=3)
    angle:float=Field(0,ge=-360,le=360)
    group:Label='BOM'
    left_align:bool=False
    margin:float=Field(0,ge=0,le=2)

def load_pdf(filename):
    check(re.fullmatch(r'[\w .()-]{1,120}\.pdf',filename,re.I) and not Path(filename).is_reserved(),'PDF basename only')
    path=workspace()/filename
    st=path.lstat()
    check(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and not getattr(st,'st_file_attributes',0)&1024 and st.st_size<=16000000,'invalid PDF')
    return path.read_bytes()

def extract(raw,page):
    import shapely as sh
    from pypdf import PdfReader
    import numpy as np
    reader=PdfReader(BytesIO(raw))
    check(not reader.is_encrypted and 1<=page<=len(reader.pages)<=100,'encrypted PDF or invalid page')
    pg=reader.pages[page-1]
    box=pg.cropbox
    w,h=float(box.width),float(box.height)
    unit=float(pg.user_unit)*25.4/72
    rot=pg.rotation%360
    check(rot in (0,90,180,270) and 0<unit*max(w,h)<=5000,'page transform')
    dims=(h,w) if rot in (90,270) else (w,h)
    size=tuple(v*unit for v in dims)
    matrix=np.eye(3)
    clip=sh.box(0,0,*size)
    stroke=fill='000000'
    lw=1
    stack=[]
    out=[]
    paths=[]
    skipped=Counter()
    paints=Counter()
    pending=False
    def point(x,y):
        u,v,_=matrix@np.array([float(x),float(y),1])
        u-=float(box.left)
        v-=float(box.bottom)
        a,b={0:(u,v),90:(v,w-u),180:(w-u,h-v),270:(h-v,u)}[rot]
        return (round(float(a)*unit,7),round(float(b)*unit,7))
    def color(a):
        return ''.join(f'{max(0,min(255,round(float(z)*255))):02X}' for z in a)
    def finish(fill_path):
        for poly in paths:
            if len(poly)<2:continue
            if fill_path and len(set(poly))<3:
                skipped['degenerate_fill']+=1
                continue
            obj=sh.Polygon(poly) if fill_path else sh.LineString(poly)
            if not obj.is_valid:
                if not fill_path:skipped['degenerate_line']+=1;continue
                obj=sh.make_valid(obj)
            if not clip.covers(obj):obj=clip.intersection(obj)
            def save(g):
                if g.is_empty:return
                if hasattr(g,'geoms'):
                    for part in g.geoms:save(part)
                    return
                if fill_path and g.geom_type=='Polygon':
                    pts=list(g.exterior.coords)[:-1]
                    if g.interiors:skipped['fill_holes']+=1
                elif not fill_path and g.geom_type=='LineString':pts=list(g.coords)
                else:return
                if len(pts)<2:return
                out.append((i,fill if fill_path else stroke,float(lw)*unit*math.sqrt(abs(float(np.linalg.det(matrix[:2,:2])))),fill_path,pts))
                check(len(out)<=50000,'path limit')
            save(obj)
    content=pg.get_contents()
    check(content is not None,'empty page')
    ops=content.operations
    check(len(ops)<=500000,'operator limit')
    for i,(a,op) in enumerate(ops):
        if op==b'q':stack.append((matrix,clip,stroke,fill,lw))
        elif op==b'Q':matrix,clip,stroke,fill,lw=stack.pop()
        elif op==b'cm':
            x,y,z,r,s,t=map(float,a)
            matrix=matrix@np.array([[x,z,s],[y,r,t],[0,0,1]])
        elif op==b'w':lw=float(a[0])
        elif op==b'RG':stroke=color(a)
        elif op==b'rg':fill=color(a)
        elif op==b'G':stroke=color(a*3)
        elif op==b'g':fill=color(a*3)
        elif op==b'm':paths.append([point(*a)])
        elif op==b'l':paths[-1].append(point(*a))
        elif op==b're':
            x,y,dx,dy=map(float,a)
            paths.append([point(x,y),point(x+dx,y),point(x+dx,y+dy),point(x,y+dy),point(x,y)])
        elif op in (b'c',b'v',b'y'):
            start=paths[-1][-1]
            end=point(*a[-2:])
            cp1=start if op==b'v' else point(*a[:2])
            cp2=end if op==b'y' else point(*a[-4:-2])
            for j in range(1,25):
                f=j/24
                paths[-1].append(tuple((1-f)**3*x+3*f*(1-f)**2*u+3*f*f*(1-f)*v+f**3*y for x,u,v,y in zip(start,cp1,cp2,end)))
            skipped['approximated_bezier']+=1
        elif op in (b'W',b'W*'):pending=True
        elif op in (b'h',b'n',b'S',b's',b'f',b'F',b'f*',b'b',b'b*',b'B',b'B*'):
            if op in (b'h',b's',b'b',b'b*') and paths and paths[-1][-1]!=paths[-1][0]:paths[-1].append(paths[-1][0])
            if op==b'h':continue
            if op in (b'f',b'F',b'f*',b'b',b'b*',b'B',b'B*'):
                paints['fills']+=1
                if len(paths)>1:skipped['compound_fill']+=1
                finish(True)
            if op in (b'S',b's',b'b',b'b*',b'B',b'B*'):
                paints['strokes']+=1
                finish(False)
            if pending:
                check(len(paths)==1 and len(paths[0])>=3,'unsupported compound clip')
                clip=clip.intersection(sh.Polygon(paths[0]))
                paints['clips']+=1
            paths=[]
            pending=False
        elif op==b'gs':
            state=pg['/Resources']['/ExtGState'][a[0]]
            if any(float(state.get(k,1))!=1 for k in ('/ca','/CA')) or state.get('/BM','/Normal')!='/Normal':skipped['transparency']+=1
        elif op not in (b'J',b'j',b'M',b'i',b'ri'):skipped[op.decode('ascii','replace')]+=1
    check(out,'no supported page vectors')
    return out,dict(paper_mm=size,rotation=rot,paint=dict(paints),paths=len(out),colors=dict(Counter(t[1] for t in out)),limitations=dict(skipped),sha256=hashlib.sha256(raw).hexdigest())

def sidecar(filename,raw,page):
    p=workspace()/(filename+'.cells.json')
    st=p.lstat()
    check(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and not getattr(st,'st_file_attributes',0)&1024 and st.st_size<1000000,'invalid sidecar')
    config=json.loads(p.read_text('utf-8-sig'))
    check(config['sha256']==hashlib.sha256(raw).hexdigest() and config['page']==page,'sidecar PDF hash/page mismatch')
    check(0<len(config['cells'])<=500,'cell limit')
    return [Cell.model_validate(r) for r in config['cells']]

def plan(filename:str,page:int=1,use_sidecar:bool=False)->dict:
    """Inspect trusted vector PDF. Rotation-aware paper mm, operator coverage, color counts and digest. No OCR."""
    raw=load_pdf(filename)
    report=extract(raw,page)[1]
    if use_sidecar:
        cells=sidecar(filename,raw,page)
        report['zones']=len(cells)
        report['zone_digest']=zone_digest(cells)
    return report

def zone_digest(cells):
    return hashlib.sha256(json.dumps([c.model_dump() for c in cells],sort_keys=True).encode()).hexdigest()

def build(raw,page,scale,cells,out):
    import ezdxf
    from ezdxf.enums import TextEntityAlignment
    from ezdxf import zoom
    check(math.isfinite(scale) and .001<=scale<=1000 and len(cells)<=500,'scale or cells')
    paths,report=extract(raw,page)
    d=ezdxf.new('R2010',units=4)
    d.styles.get('Standard').dxf.font='simsun.ttc'
    m=d.modelspace()
    colors={'000000':7,'FF0000':1,'00FF00':3,'00FFFF':4,'0000FF':5,'FFFF00':2,'FFFFFF':7,'FFBF7F':32}
    for rgb in report['colors']:
        l=d.layers.add('PDF_'+rgb,color=colors.get(rgb,7))
        if rgb not in colors or rgb in ('FFFFFF','FFBF7F'):l.rgb=tuple(bytes.fromhex(rgb))
    if cells:d.layers.add('EDIT_TEXT',color=3)
    replaced=[[] for _ in cells]
    mapping=[]
    for i,rgb,lw,fill,pts in paths:
        if cells and not fill:
            xs,ys=zip(*pts)
            x,y,u,v=min(xs),min(ys),max(xs),max(ys)
            hits=[j for j,c in enumerate(cells) if c.rgb.upper()==rgb and c.lower[0]-c.margin<=x<=u<=c.upper[0]+c.margin and c.lower[1]-c.margin<=y<=v<=c.upper[1]+c.margin and c.lower[0]<=(x+u)/2<=c.upper[0] and c.lower[1]<=(y+v)/2<=c.upper[1] and not(c.margin and (u-x)>.85*(c.upper[0]-c.lower[0]) and y==v)]
            check(len(hits)<=1,'overlapping replacement zones')
            if hits:replaced[hits[0]].append(i);continue
        a={'layer':'PDF_'+rgb}
        coords=[(x*scale,y*scale) for x,y in pts]
        if fill:
            entity=m.add_hatch(color=256,dxfattribs=a)
            entity.paths.add_polyline_path(coords,is_closed=True)
        else:
            from ezdxf.lldxf.const import VALID_DXF_LINEWEIGHTS
            a['lineweight']=min((v for v in VALID_DXF_LINEWEIGHTS if v>=0),key=lambda v:abs(lw*100-v))
            if len(coords)==2:entity=m.add_line(*coords,dxfattribs=a)
            else:
                closed=coords[0]==coords[-1]
                entity=m.add_lwpolyline(coords[:-1] if closed else coords,close=closed,dxfattribs=a)
        mapping.append((i,entity.dxf.handle))
    for j,c in enumerate(cells):
        check(replaced[j],f'no matching strokes for cell {j}: {c.text}')
        x,y=c.lower;u,v=c.upper
        t=m.add_text(c.text,height=c.height*scale,rotation=c.angle,dxfattribs=dict(layer='EDIT_TEXT',width=c.factor,color=colors.get(c.rgb.upper(),7)))
        if c.left_align:t.set_placement((x*scale,(y+v)*scale/2),align=TextEntityAlignment.MIDDLE_LEFT)
        else:t.set_placement(((x+u)*scale/2,(y+v)*scale/2),align=TextEntityAlignment.MIDDLE_CENTER)
        mapping.extend((i,t.dxf.handle) for i in replaced[j])
    zoom.extents(m)
    f=out/'assembly.dxf'
    d.saveas(f)
    checkdoc=ezdxf.readfile(f)
    audit=checkdoc.audit()
    check(not audit.errors and not audit.fixes and len(m)==len(checkdoc.modelspace()),'DXF audit failed')
    check(all(checkdoc.entitydb.get(h) is not None for _,h in mapping),'handle mismatch')
    report.update(scale=scale,page=page,editable_text=len(cells),replaced_paths=sum(map(len,replaced)),types=dict(Counter(e.dxftype() for e in m)),dxf_sha256=hashlib.sha256(f.read_bytes()).hexdigest(),review_required=True)
    (out/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
    (out/'cells.json').write_text(json.dumps([c.model_dump() for c in cells],indent=2,ensure_ascii=False),encoding='utf8')
    with (out/'paths.csv').open('w',newline='',encoding='utf8') as fp:
        w=csv.writer(fp);w.writerow(['pdf_operation','dxf_handle']);w.writerows(mapping)
    return report

def export(filename:str,sha256:str,page:int=1,scale:float=1,cells:list[Cell]|None=None,sidecar_digest:str='')->dict:
    """Reconstruct vector PDF as new layered DXF. Scale is model mm / paper mm. Optional confirmed text zones in lower-left paper mm replace only enclosed matching color strokes."""
    check(os.getenv('CAXA_MCP_MODE')=='sandbox_write','read only')
    root=workspace()
    raw=load_pdf(filename)
    check(hashlib.sha256(raw).hexdigest()==sha256,'stale PDF')
    if sidecar_digest:
        check(cells is None,'choose sidecar or inline')
        cells=sidecar(filename,raw,page)
        check(zone_digest(cells)==sidecar_digest,'stale zones')
    check(ctypes.windll.user32.MessageBoxW(None,f'{filename} 第 {page} 页，比例系数 {scale}，替换 {len(cells or [])} 处文字。输出到 {root}，确认？','CAXA PDF',0x124)==6,'declined')
    check(workspace()==root and load_pdf(filename)==raw,'source changed')
    with tempfile.TemporaryDirectory(dir=root) as temp:
        p=Path(temp)/'result'
        p.mkdir()
        result=build(raw,page,scale,cells or [],p)
        target=root/('Assembly-'+uuid.uuid4().hex)
        p.rename(target)
    return dict(directory=str(target),host_input=target.name+'/assembly.dxf',**result)

