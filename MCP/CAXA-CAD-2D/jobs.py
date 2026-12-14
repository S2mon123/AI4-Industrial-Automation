"""Audited isolated CAXA desktop operations. Never target a user window."""
from __future__ import annotations
import ctypes,hashlib,json,os,re,stat,subprocess,sys,uuid,math
from collections import Counter
from pathlib import Path
from typing import Literal
from core import DrawingSpec,check,Strict,Field,Pt,Label
from host import discover
from exchange import workspace
from engineering import review

class Change(Strict):
    handle:str=Field(pattern='^[A-F0-9]{1,16}$')
    action:Literal['move','text','radius','layer','attribute','rotate','delete','copy']
    delta:Pt|None=None
    value:Label|None=None
    tag:Label|None=None
    number:float|None=None
    origin:Pt|None=None

def source(name):
    if re.fullmatch(r'Assembly-[a-f0-9]{32}/assembly\.dxf',name):
        p=safe_file(workspace()/name)
        check(p.stat().st_size<=32000000,'oversized assembly DXF')
        return p.read_bytes()
    check(re.fullmatch(r'[\w .()-]{1,110}\.(dxf|exb)',name,re.I) and not Path(name).is_reserved(),'local DXF/EXB basename required')
    p=workspace()/name
    st=p.lstat()
    check(stat.S_ISREG(st.st_mode) and not getattr(st,'st_file_attributes',0)&1024 and st.st_nlink==1 and 0<st.st_size<=32000000,'unsafe or oversized file')
    raw=p.read_bytes()
    check(len(raw)==st.st_size,'source changed')
    return raw

def sha(raw):return hashlib.sha256(raw).hexdigest()

def fingerprint(filename:str)->dict:
    """Read SHA-256 of a trusted local EXB or DXF before requesting an operation."""
    raw=source(filename)
    if filename.lower().endswith('.exb'):check(raw.startswith(bytes.fromhex('d0cf11e0a1b11ae1')),'EXB signature')
    return dict(filename=filename,sha256=sha(raw),bytes=len(raw))

def folder(job_id):
    check(re.fullmatch('[a-f0-9]{32}',job_id),'invalid job id')
    return workspace()/('CAXA-'+job_id)

def safe_file(path):
    for p in (path.parent,path):
        check(not getattr(p.lstat(),'st_file_attributes',0)&1024,'unexpected link')
    check(path.is_file() and path.stat().st_nlink==1,'unsafe result')
    return path

def result(job_id:str)->dict:
    """Fetch persisted job outcome after completion or interruption. Do not replay unknown outcomes."""
    f=folder(job_id)
    info=json.loads(safe_file(f/'status.json').read_text('utf8'))
    if (f/'session.json').is_file():
        info['session']=json.loads(safe_file(f/'session.json').read_text('utf8'))
    return info

def job_dxf(job_id):
    f=folder(job_id)
    data=result(job_id)
    check(data['status'] in ['VERIFIED','REVIEW_REQUIRED','READBACK'],'no usable readback')
    p=safe_file(f/'readback.dxf')
    check(sha(p.read_bytes())==data['dxf_sha256'],'changed readback')
    return p

def inventory(job_id:str,kind:str='',layer:str='',start:int=0,limit:int=80)->dict:
    """Inspect a verified job DXF, including block attributes, layers and model handles. Handles are scoped to this job."""
    import ezdxf
    from exchange import inventory_rows
    p=job_dxf(job_id)
    d=ezdxf.readfile(p)
    report=inventory_rows(d,sha(p.read_bytes()),layer,kind,start,limit)
    report['layer_properties']=[dict(name=l.dxf.name,color=l.color,locked=l.is_locked(),visible=not l.is_off() and not l.is_frozen(),printable=bool(l.dxf.plot),weight=l.dxf.lineweight,pattern=l.dxf.linetype) for l in d.layers]
    report['blocks']=[b.name for b in d.blocks if not b.name.startswith('*')][:500]
    return report

def modify(doc,changes):
    m=doc.modelspace()
    by_handle={e.dxf.handle:e for e in m}
    for op in changes:
        e=by_handle.get(op.handle)
        check(e is not None and e.is_alive,'missing model handle '+op.handle)
        check(not doc.layers.get(e.dxf.layer).is_locked(),'locked layer')
        if op.action=='delete':m.delete_entity(e)
        elif op.action in ('copy','move'):
            check(op.delta and op.delta!=(0,0),'delta required')
            if op.action=='copy':
                e=e.copy()
                m.add_entity(e)
            e.translate(*op.delta,0)
        elif op.action=='rotate':
            from ezdxf.math import Matrix44
            check(op.origin and op.number is not None,'origin and degrees required')
            x,y=op.origin
            e.transform(Matrix44.translate(-x,-y,0)@Matrix44.z_rotate(math.radians(op.number))@Matrix44.translate(x,y,0))
        elif op.action=='layer':
            check(op.value in doc.layers and not doc.layers.get(op.value).is_locked(),'unknown or locked layer')
            e.dxf.layer=op.value
        elif op.action=='radius':
            check(e.dxftype() in ('ARC','CIRCLE') and op.number and op.number>0,'radius requires circle/arc and positive number')
            e.dxf.radius=op.number
        elif op.action=='attribute':
            check(e.dxftype()=='INSERT' and op.tag and op.value,'block tag and value required')
            attrs=[a for a in e.attribs if a.dxf.tag.casefold()==op.tag.casefold()]
            check(len(attrs)==1,'missing or ambiguous tag')
            attrs[0].dxf.text=op.value
        elif op.action=='text':
            check(e.dxftype() in ('TEXT','MTEXT') and op.value,'text value required')
            if e.dxftype()=='TEXT':e.dxf.text=op.value
            else:
                check(not any(c in op.value for c in '\\{}'),'MTEXT expects plain text')
                e.text=op.value

def features(doc):
    def xy(p):return tuple(round(float(v),4) for v in tuple(p)[:2])
    rows=Counter()
    types=Counter()
    for e in doc.modelspace():
        t=e.dxftype()
        a=e.dxf
        types[t]+=1
        layer=a.layer
        if t=='LINE':key=(t,layer,xy(a.start),xy(a.end))
        elif t in ('ARC','CIRCLE'):key=(t,layer,xy(a.center),round(a.radius,4),*((round(a.start_angle%360,4),round(a.end_angle%360,4)) if t=='ARC' else ()))
        elif t in ('TEXT','MTEXT'):
            key=('text',layer,e.plain_text(),xy(e.get_placement()[1] if t=='TEXT' else a.insert),round(a.height if t=='TEXT' else a.char_height,4),round((a.rotation if t=='TEXT' else e.get_rotation())%360,4))
        elif t=='LWPOLYLINE':key=(t,layer,bool(e.closed),tuple(xy(p) for p in e.vertices_in_wcs()))
        elif t=='INSERT':key=(t,layer,a.name,xy(a.insert),tuple(sorted((v.dxf.tag,v.dxf.text) for v in e.attribs)))
        else:key=(t,layer)
        rows[key]+=1
    return rows,types

def plan(filename:str='',spec:DrawingSpec|None=None,page:int=1,parent:str='',changes:list[Change]|None=None)->dict:
    """Plan one native job. Use exactly one of filename, spec, or parent readback job with handle changes. No files created."""
    check(sum(map(bool,(filename,spec,parent)))==1,'select a single input')
    check(not changes or parent,'edits require parent job')
    check(1<=page<=(len(spec.sheets) if spec else 1),'page')
    check(not parent or changes and len(changes)<=200,'1 to 200 changes')
    if spec:
        report=review(spec)
        check(report['wiring']['status']!='FAIL','wiring failed')
        value=spec.digest()
    elif filename:value=fingerprint(filename)['sha256']
    else:
        import ezdxf
        f=job_dxf(parent)
        value=sha(f.read_bytes())
        modify(ezdxf.readfile(f),changes)
    if filename and filename.lower().endswith('.dxf'):
        import ezdxf
        doc=ezdxf.readfile(workspace()/filename)
        check(0<len(doc.modelspace())<=50000,'empty or oversized DXF')
    app=discover()
    op='EXB_READBACK' if filename.lower().endswith('.exb') else 'NEW_EXB'
    payload=dict(workspace=str(workspace()),app=app,input=filename or parent or spec.title,operation=op,sha256=value,page=page,changes=[c.model_dump() for c in changes or []])
    return dict(**payload,digest=sha(json.dumps(payload,sort_keys=True).encode()),job_id=uuid.uuid4().hex,warning='Desktop copy. DXF exchange can change blocks, styles and associations. Review required.')

def save_status(f,info):
    tmp=f/'status.part'
    with tmp.open('x',encoding='utf8') as out:json.dump(info,out,ensure_ascii=False,indent=2)
    tmp.replace(f/'status.json')

def execute(job_id:str,digest:str,filename:str='',spec:DrawingSpec|None=None,page:int=1,parent:str='',changes:list[Change]|None=None)->dict:
    """Require local Windows approval. Run a planned job once, reopen in CAXA and export DXF evidence."""
    check(os.getenv('CAXA_MCP_MODE')=='sandbox_write','read-only')
    f=folder(job_id)
    if f.exists():
        saved=result(job_id)
        check(saved['digest']==digest,'job id already used for another plan')
        return saved
    kw=dict(filename=filename,spec=spec,page=page,parent=parent,changes=changes)
    p=plan(**kw)
    check(p['digest']==digest,'plan changed')
    check(p['app']['status']=='DETECTED','CAXA 2024 build unavailable')
    msg=f"{p['operation']}  {p['input']}  第 {page} 页，修改 {len(changes or [])} 项\n新目录 {f}\n程序 {p['app']['exe']}\n{digest}\n使用本地可信副本继续？"
    check(ctypes.windll.user32.MessageBoxW(None,msg,'CAXA MCP',0x124)==6,'declined')
    check(plan(**kw)['digest']==digest and f==folder(job_id),'changed while approving')
    return run_job(f,p,**kw)

def run_job(f,p,filename='',spec=None,page=1,parent='',changes=None):
    import ezdxf,win32event,win32api
    check(f.parent==workspace() and not f.exists(),'invalid job destination')
    handle=win32event.CreateMutex(None,False,'Local\\EngiAxisCAXA2024')
    try:
        check(win32event.WaitForSingleObject(handle,0) in (0,128),'host busy')
        try:
            f.mkdir()
            meta=dict(job_id=f.name[5:],directory=str(f),operation=p['operation'],digest=p['digest'],status='PREPARING',host_version=p['app']['version'])
            save_status(f,meta)
            try:
                source_path=f/('EA-'+meta['job_id'][:12]+('.exb' if p['operation']=='EXB_READBACK' else '.dxf'))
                if spec:
                    from exporter import draw
                    check(spec.digest()==p['sha256'],'changed spec')
                    draw(spec,spec.sheets[page-1],page,source_path)
                elif parent:
                    file=job_dxf(parent)
                    check(sha(file.read_bytes())==p['sha256'],'changed parent')
                    d=ezdxf.readfile(file)
                    modify(d,changes)
                    d.saveas(source_path)
                else:
                    raw=source(filename)
                    check(sha(raw)==p['sha256'],'changed file')
                    source_path.write_bytes(raw)
                if source_path.suffix=='.dxf':before=features(ezdxf.readfile(source_path))
                meta.update(status='RESULT_UNKNOWN',source=source_path.name)
                save_status(f,meta)
                check(discover()==p['app'],'CAXA installation changed')
                worker=Path(__file__).with_name('convert_exb.py').resolve()
                (f/'plan.json').write_text(json.dumps(p,ensure_ascii=False,indent=2),encoding='utf8')
                proc=subprocess.run([sys.executable,'-X','utf8',str(worker),str(source_path)],cwd=worker.parent,capture_output=True,timeout=160,creationflags=subprocess.CREATE_NO_WINDOW)
                if proc.returncode:
                    (f/'diagnostics.txt').write_bytes(proc.stderr[-6000:])
                    raise RuntimeError('host failed, inspect diagnostics.txt')
                meta.update(json.loads(proc.stdout))
                if source_path.suffix=='.exb':meta['status']='READBACK'
                else:
                    after=features(ezdxf.readfile(f/'readback.dxf'))
                    lost=before[0]-after[0]
                    extra=after[0]-before[0]
                    meta.update(before=dict(before[1]),unmatched_input=lost.total(),unmatched_output=extra.total(),examples=[str(k)[:180] for k in list(lost)[:8]])
                    meta['status']='REVIEW_REQUIRED' if lost or extra or before[1]!=after[1] or meta['font_fallback'] or set(after[1])-{'LINE','CIRCLE','ARC','LWPOLYLINE'} else 'VERIFIED'
            except Exception as exc:
                if meta['status']=='PREPARING':meta['status']='FAILED'
                meta['error']=str(exc)[:400]
            save_status(f,meta)
            return meta
        finally:win32event.ReleaseMutex(handle)
    finally:win32api.CloseHandle(handle)
