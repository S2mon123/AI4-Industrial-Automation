from pathlib import Path
import sys,os,tempfile,hashlib,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import assembly,jobs,ezdxf
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject,NameObject,NumberObject
with tempfile.TemporaryDirectory(prefix='装配图 ') as td:
    root=Path(td)
    os.environ['CAXA_MCP_WORKSPACE']=td
    f=root/'A2.pdf'
    writer=PdfWriter()
    pg=writer.add_blank_page(width=300,height=400)
    pg[NameObject('/Rotate')]=NumberObject(270)
    obj=DecodedStreamObject()
    obj.set_data(b'q 0 0 200 200 re W n 1 0 0 RG 1 w 10 30 m 250 30 l S Q 0 1 0 RG 50 50 m 60 60 l S 0 0 1 rg 25 20 m 28 20 l 28 24 l h f*')
    pg[NameObject('/Contents')]=writer._add_object(obj)
    writer.write(f)
    paths,report=assembly.extract(f.read_bytes(),1)
    assert report['rotation']==270 and report['paint']==dict(strokes=2,clips=1,fills=1)
    assert abs(paths[0][-1][-1][1]-200*25.4/72)<1e-6
    c=assembly.Cell(lower=(118,15),upper=(126,23),height=3,text='编号',rgb='00FF00')
    side=root/'A2.pdf.cells.json'
    side.write_text(json.dumps(dict(sha256=report['sha256'],page=1,cells=[c.model_dump()])))
    assert assembly.plan(f.name,1,True)['zone_digest']==assembly.zone_digest([c])
    dest=root/('Assembly-'+'e'*32)
    dest.mkdir()
    r=assembly.build(f.read_bytes(),1,2,[c],dest)
    assert r['types']==dict(LINE=1,TEXT=1,HATCH=1)
    assert jobs.plan(filename=dest.name+'/assembly.dxf')['sha256']==r['dxf_sha256']
    text=ezdxf.readfile(dest/'assembly.dxf').modelspace().query('TEXT').first
    assert text.dxf.text=='编号' and tuple(text.dxf.align_point)[:2]==(244,38)
    try:assembly.sidecar(f.name,b'new',1)
    except ValueError:pass
    else:raise AssertionError('stale sidecar')
    print('PASS PDF rotation, clipping, scale, fill, confirmed labels, source hash and handoff')

