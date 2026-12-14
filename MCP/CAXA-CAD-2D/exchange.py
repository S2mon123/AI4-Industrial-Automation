import os,stat,re,io,hashlib
from pathlib import Path
from collections import Counter
from core import check,DrawingSpec

def workspace():
    p=Path(os.getenv('CAXA_MCP_WORKSPACE',''))
    check(p.is_absolute() and not str(p).startswith(('\\\\','//')) and '..' not in p.parts,'set local absolute CAXA_MCP_WORKSPACE')
    if os.name=='nt':
        import ctypes
        check(ctypes.windll.kernel32.GetDriveTypeW(p.anchor) in (2,3),'local disk required')
    for x in [*p.parents,p]:
        check(not getattr(x.lstat(),'st_file_attributes',0)&1024,'reparse point')
    check(p.is_dir(),'missing workspace')
    return p.resolve(strict=True)

def load(name):
    import ezdxf
    check(re.fullmatch(r'[\w .()-]{1,120}\.dxf',name,re.I) and not Path(name).is_reserved(),'DXF basename only')
    path=workspace()/name
    st=path.lstat()
    check(stat.S_ISREG(st.st_mode) and not getattr(st,'st_file_attributes',0)&1024 and st.st_nlink==1 and st.st_size<=8000000,'unsafe or oversized DXF')
    raw=path.read_bytes()
    check(b'\0' not in raw and raw.count(b'\n')<=500000,'ASCII DXF only')
    try:text=raw.decode('utf-8-sig')
    except UnicodeDecodeError:text=raw.decode('gb18030')
    d=ezdxf.read(io.StringIO(text,newline=None))
    check(len(d.modelspace())<=30000,'model too large')
    return d,hashlib.sha256(raw).hexdigest()

def inspect_dxf(name,layer,kind,start,limit):
    d,sha=load(name)
    return inventory_rows(d,sha,layer,kind,start,limit)

def inventory_rows(d,sha,layer,kind,start,limit):
    check(start>=0 and 1<=limit<=200,'pagination')
    rows=[]
    counts=Counter()
    for e in d.modelspace():
        t=e.dxftype()
        counts[t]+=1
        if layer and e.dxf.layer!=layer or kind and t!=kind.upper():continue
        row={'handle':e.dxf.handle,'layer':e.dxf.layer,'type':t}
        for k in ('center','start','end','insert','radius','name','text','start_angle','end_angle','align_point','halign','valign','rotation','height','width','style','color','lineweight'):
            if e.dxf.hasattr(k):
                v=e.dxf.get(k)
                row[k]=list(v) if hasattr(v,'x') else v[:500] if isinstance(v,str) else v
        if t=='INSERT':row['attributes']=[(a.dxf.tag,a.dxf.text[:200]) for a in e.attribs[:100]]
        rows.append(row)
    return dict(sha256=sha,units_code=d.units,layers=[l.dxf.name for l in d.layers],layouts=d.layout_names(),counts=dict(counts),matched=len(rows),rows=rows[start:start+limit])

def convert(name,digest,paper,delta,handles):
    d,sha=load(name)
    check(sha==digest and d.units==4,'file changed or not mm')
    out=[]
    selected=set(handles)
    for e in d.modelspace():
        if selected and e.dxf.handle not in selected:continue
        a=e.dxf
        t=e.dxftype()
        check(a.get('extrusion',(0,0,1))==(0,0,1),'non-planar OCS')
        def pt(p):
            check(len(p)==2 or p[2]==0,'not XY plane')
            return p[0]+delta[0],p[1]+delta[1]
        item=dict(id='H'+a.handle,layer=a.layer,type=t.lower())
        if t=='LINE':item.update(points=[pt(a.start),pt(a.end)])
        elif t in ('CIRCLE','ARC'):
            item.update(points=[pt(a.center)],radius=a.radius)
            if t=='ARC':item['angles']=(a.start_angle,a.end_angle)
        elif t=='LWPOLYLINE':
            check(not e.has_arc and not e.has_width and a.elevation==0,'bulge, width or elevation')
            item.update(type='polyline',points=[pt(p) for p in e.get_points('xy')],closed=e.closed)
        elif t=='TEXT':
            check(not any((a.oblique,a.text_generation_flag)),'complex TEXT')
            align,pos,other=e.get_placement()
            check(other is None and align.name not in ('MIDDLE','ALIGNED','FIT'),'unsupported alignment')
            font=d.styles.get(a.style).dxf.font.lower()
            check(font in ('simhei.ttf','simsun.ttc','arial.ttf','tahoma.ttf'),'unsupported font '+font)
            item.update(points=[pt(pos)],height=a.height,text=a.text,alignment=align.name,width_factor=a.width,rotation=a.rotation%360,font=font)
        else:raise ValueError('unsupported '+t+' '+a.handle+'; explicitly select handles')
        out.append(item)
    check(not selected or len(out)==len(selected),'missing handles')
    return DrawingSpec(title='DXF subset',sheets=[dict(id='S1',paper=paper,entities=out)])
