import os,sys,tempfile,math,json,hashlib
from pathlib import Path
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
from server import *
from exporter import export
import ezdxf
def reject(f,*args,**kw):
    try:f(*args,**kw)
    except (ValueError,OSError):return
    raise AssertionError(f)
with tempfile.TemporaryDirectory(prefix='工程 交付 ') as temp:
    root=Path(temp)
    os.environ['CAXA_MCP_WORKSPACE']=temp
    os.environ['CAXA_MCP_MODE']='read'
    aligns=['LEFT','CENTER','RIGHT','TOP_LEFT','TOP_CENTER','TOP_RIGHT','MIDDLE_LEFT','MIDDLE_CENTER','MIDDLE_RIGHT','BOTTOM_LEFT','BOTTOM_CENTER','BOTTOM_RIGHT']
    ents=[dict(id=f'T{i}',type='text',points=[[70+100*(i%3),60+45*(i//3)]],rotation=30*i,height=4,width_factor=.75,alignment=a,text='继电器 K1',layer='元件') for i,a in enumerate(aligns)]
    spec=DrawingSpec(title='文字定位验收',layers={'元件':dict(color=3,weight=35,pattern='EA_DASH',locked=True)},sheets=[dict(id='s',entities=ents)])
    r=export(spec,root)
    f=Path(r['directory'])/'page-01.dxf'
    target=root/'test.dxf'
    target.write_bytes(f.read_bytes())
    row=ezdxf.readfile(f).layers.get('元件')
    assert row.color==3 and row.is_locked() and row.dxf.lineweight==35
    handles=[e.dxf.handle for e in ezdxf.readfile(f).modelspace().query('TEXT') if e.dxf.layer=='元件']
    extracted=DrawingSpec(**caxa_extract_dxf(target.name,hashlib.sha256(target.read_bytes()).hexdigest(),handles=handles)['spec'])
    assert [e.alignment for e in extracted.sheets[0].entities]==aligns
    reject(edit,spec,[Edit(action='delete',ids=['T1'])])
    e=DrawingSpec(**caxa_example('electrical'))
    moved=edit(e,[Edit(action='move',ids=['X1','X2'],delta=(5,-20))])
    assert trace(moved)['status']=='PASS' and trace(e)['status']=='PASS'
    assert moved.wiring.anchors['X1:1']==(95,100)
    print('PASS alignment / layer / terminal movement')
    lines=DrawingSpec(title='corner',sheets=[dict(id='s',entities=[dict(type='line',id='a',points=[[100,100],[150,100]]),dict(type='line',id='b',points=[[100,100],[100,150]])])])
    for mode in ('fillet','chamfer'):
        d=DrawingSpec(**corner(lines,'a','b','c',10,mode)['spec'])
        if mode=='fillet':assert math.dist(d.sheets[0].entities[-1].points[0],(110,110))<1e-6
        export(d,root)
    reject(corner,lines,'a','b','c',51)
    assert len(pattern(lines,['a'],(100,100),4,90,'r')['spec']['sheets'][0]['entities'])==5
    plan=jobs.plan(filename=target.name)
    reject(jobs.execute,plan['job_id'],plan['digest'],filename=target.name)
    reject(jobs.fingerprint,'../test.dxf')
    reject(jobs.result,'x')
    os.environ['CAXA_MCP_MODE']='sandbox_write'
    target.write_bytes(b'changed')
    reject(jobs.execute,plan['job_id'],plan['digest'],filename=target.name)
    doc=ezdxf.new('R2010')
    block=doc.blocks.new('RELAY')
    block.add_circle((0,0),3)
    block.add_attdef('TAG',(0,4),height=2)
    ref=doc.modelspace().add_blockref('RELAY',(10,10))
    ref.add_auto_attribs({'TAG':'K1'})
    jobs.modify(doc,[jobs.Change(handle=ref.dxf.handle,action='attribute',tag='TAG',value='K2')])
    assert ref.get_attrib('TAG').dxf.text=='K2'
    print('PASS corner / pattern / stale plan / block attribute')


    panel=DrawingSpec(**caxa_example('panel'))
    dx=ezdxf.readfile(Path(export(panel,root)['directory'])/'page-01.dxf')
    assert [r.get_attrib('TAG').dxf.text for r in dx.modelspace().query('INSERT')]==['K1','K2','K3','K4']
    print('PASS block placement')

    folder=jobs.folder('e'*32)
    folder.mkdir()
    sample=folder/'readback.dxf'
    dx.saveas(sample)
    jobs.save_status(folder,dict(status='READBACK',dxf_sha256=jobs.sha(sample.read_bytes())))
    assert snapshot('e'*32,(25,50),(390,210)).data.startswith(b'\x89PNG')
    assert jobs.inventory('e'*32,kind='INSERT')['matched']==4
    sample.write_bytes(b'changed')
    reject(jobs.inventory,'e'*32)
    print('PASS readback snapshot / modified file rejection')
