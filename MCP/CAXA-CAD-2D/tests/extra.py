from pathlib import Path
import sys,os,tempfile,json
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
from core import DrawingSpec
from wiring import trace
from exporter import export
from rebuild import rebuild
from shop import schedule,annotate,Callout
from PIL import Image,ImageDraw
from pypdf import PdfReader
import ezdxf

def get(k):return DrawingSpec.model_validate_json((base/'examples'/f'{k}.json').read_bytes())
def reject(f,*a):
    try:f(*a)
    except ValueError:return
    raise AssertionError('expected rejection')

with tempfile.TemporaryDirectory(prefix='试用 ') as tmp:
    root=Path(tmp)
    os.environ['CAXA_MCP_WORKSPACE']=tmp
    s=get('electrical')
    assert trace(s)['status']=='PASS'
    cases=[]
    d=s.model_dump()
    d['sheets'][0]['entities'][2]['points'][0]=(91,120)
    cases.append((d,'unwired'))
    d=s.model_dump()
    d['sheets'][0]['entities'].append(dict(type='line',points=[[90,100],[90,120]],layer='WIRE',id='short'))
    cases.append((d,'short'))
    d=s.model_dump()
    d['wiring']['links'][0]['end'],d['wiring']['links'][1]['end']=(165,100),(165,120)
    cases.append((d,'open'))
    d=s.model_dump()
    d['sheets'][0]['entities'].append(dict(type='line',points=[[140,80],[140,150]],layer='WIRE',id='cross'))
    cases.append((d,'unsplit_contact'))
    for d,why in cases:
        obj=DrawingSpec(**d)
        assert why in [i[0] for i in trace(obj)['errors']],why
        reject(export,obj,root)
    assert not list(root.iterdir())
    print('wiring PASS')
    im=Image.new('L',(240,180),255)
    ImageDraw.Draw(im).rectangle((20,15,180,85),outline=0,width=2)
    im.save(root/'square.png')
    spec=DrawingSpec(**rebuild('square.png',.5)['spec'])
    assert len(spec.sheets[0].entities)==4
    reject(rebuild,'square.png',0)
    reject(rebuild,'../square.png',1)
    reject(rebuild,'CON.pdf',1)
    print('raster PASS')
    from matplotlib.figure import Figure
    fig=Figure(figsize=(4,3))
    ax=fig.add_axes([0,0,1,1])
    ax.axis('off')
    ax.plot([0,1],[0,1])
    ax.set(xlim=(0,1),ylim=(0,1))
    fig.savefig(root/'lines.pdf')
    r=rebuild('lines.pdf',1)
    e=DrawingSpec(**r['spec']).sheets[0].entities[0]
    assert abs(e.measure()['length']-127)<.001,e
    print('pdf PASS')
    a=DrawingSpec(**schedule(get('assembly'))['spec'])
    assert schedule(a)['plan']['digest']==a.digest()
    path=Path(export(a,root)['directory'])
    assert len(PdfReader(path/'review.pdf').pages)==2
    assert any(e.dxf.text=='P01' for e in ezdxf.readfile(path/'page-02.dxf').modelspace().query('TEXT'))
    print('assembly PASS')
    p=get('plate')
    a=Callout(id='A1',target='plate',kind='datum',anchor=(80,70),value='A')
    b=Callout(id='G1',target='H0_0',kind='tolerance',anchor=(45,140),value='0.02',reference='A1')
    reject(annotate,p,'S1',[b])
    export(DrawingSpec(**annotate(p,'S1',[a,b])['spec']),root)
    print('annotations PASS')
