import sys,os,tempfile,asyncio,time,logging,hashlib,shutil
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from server import *
from exporter import export
import ezdxf
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
logging.disable(logging.INFO)

def reject(fn,*args,**kw):
    try:fn(*args,**kw)
    except (ValueError,OSError):return
    raise AssertionError(fn)

async def smoke(cwd):
    t=time.monotonic()
    async with stdio_client(StdioServerParameters(command=sys.executable,args=['-u',str(root/'server.py')],cwd=cwd,env={'CAXA_MCP_WORKSPACE':cwd,'CAXA_MCP_MODE':'read'})) as (rx,tx):
        async with ClientSession(rx,tx) as c:
            await c.initialize()
            tools=await c.list_tools()
            print('list',len(tools.tools),round(time.monotonic()-t,2))
            assert len(tools.tools)==29
            p=caxa_example('plate')
            drawing=ezdxf.new('R2010',units=4)
            drawing.modelspace().add_circle((90,90),10)
            f=Path(cwd)/'input.dxf'
            drawing.saveas(f)
            h=hashlib.sha256(f.read_bytes()).hexdigest()
            from PIL import Image,ImageDraw
            img=Image.new('L',(200,100),255)
            ImageDraw.Draw(img).rectangle((20,15,180,85),outline=0)
            img.save(Path(cwd)/'test.png')
            from matplotlib.figure import Figure
            fig=Figure(figsize=(3,2))
            ax=fig.add_axes([0,0,1,1])
            ax.axis('off')
            ax.plot([0,1],[0,1])
            fig.savefig(Path(cwd)/'sample.pdf')
            assert (await c.call_tool('caxa_assembly_export',dict(filename='sample.pdf',sha256='bad'))).isError
            for n,args in [
                    ('assembly_plan',dict(filename='sample.pdf')),
                    ('insert_blocks',dict(spec=p,sheet='S1',definitions=[dict(name='COIL',geometry=[dict(id='edge',type='rectangle',points=[[-5,-3],[5,3]])])],placements=[dict(name='COIL',id='K1',point=[55,55])])),
                    ('host_fingerprint',dict(filename=f.name)),
                    ('host_plan',dict(spec=p)),
                    ('polar_array',dict(spec=p,ids=['H0_0'],center=[218,158],count=2,step_degrees=90,prefix='P')),
                    ('corner',dict(spec=dict(title='demo',sheets=[dict(id='S1',entities=[dict(type='line',id='a',points=[[40,40],[90,40]]),dict(type='line',id='b',points=[[40,40],[40,90]])])]),first='a',second='b',new_id='c',amount=5)),
                    ('rebuild',dict(filename='test.png',scale=1)),
                    ('trace',dict(spec=caxa_example('electrical'))),
                    ('schedule',dict(spec=caxa_example('assembly'))),
                    ('annotate',dict(spec=p,sheet='S1',notes=[dict(id='K',target='plate',anchor=[65,68],kind='datum',value='A')])),
                    ('example',{'name':'assembly'}),
                    ('query',dict(spec=p,kind='circle')),
                    ('edit',dict(spec=p,operations=[dict(action='radius',ids=['H0_0'],value=7)])),
                    ('compare',dict(before=p,after=p)),
                    ('inspect_dxf',dict(filename=f.name)),
                    ('extract_dxf',dict(filename=f.name,sha256=h)),
                    ('compare_dxf',dict(first=f.name,second=f.name)),
                    ('contour',dict(spec=p,sheet='S1',outer='plate',holes=['H0_0'])),
                    ('tolerance_stack',dict(links=[dict(id='a',nominal=100,lower=-0.1,upper=0.1)]))]:
                r=await c.call_tool('caxa_'+n,args)
                assert not r.isError,(n,r.content[0])
            for n,a in [('health',{}),('plate',{}),('plan',dict(spec=caxa_example())),('preview',dict(spec=caxa_example('plate')))]:
                print(n,flush=True);res=await c.call_tool('caxa_'+n,a)
                assert not res.isError,res.content[0]
            for tool,kwargs in [('host_execute',dict(job_id='a'*32,digest='bad',spec=p)),('host_snapshot',dict(job_id='a'*32)),('host_result',dict(job_id='a'*32)),('host_inventory',dict(job_id='a'*32))]:
                assert (await c.call_tool('caxa_'+tool,kwargs)).isError
            assert (await c.call_tool('caxa_export',dict(spec=caxa_example(),digest='bad'))).isError
            t=time.monotonic()
    print('EOF',round(time.monotonic()-t,2))

with tempfile.TemporaryDirectory(prefix='中文 工作区 ') as tmp:
    os.environ.update(CAXA_MCP_WORKSPACE=tmp,CAXA_MCP_MODE='read')
    if '--offline' not in sys.argv:asyncio.run(asyncio.wait_for(smoke(tmp),25))
    for name in ['shaft','assembly','electrical','plate']:
        d=DrawingSpec(**caxa_example(name))
        assert not review(d)['issues']
        result=export(d,Path(tmp))
        folder=Path(result['directory'])
        audit=json.loads((folder/'audit.json').read_text())
        for f,h in audit['sha256'].items():assert hashlib.sha256((folder/f).read_bytes()).hexdigest()==h
        print(name,list(audit['sha256']))
        assert len(audit['handles'])==len(d.sheets)
        if name=='plate':
            path=shutil.copy(folder/'page-01.dxf',Path(tmp)/'样 件.dxf')
            old=Path(path).read_bytes()
            r=caxa_inspect_dxf('样 件.dxf',kind='CIRCLE')
            print(r['counts']);assert r['matched']==6
            sel=[row['handle'] for row in r['rows']]
            reject(caxa_extract_dxf,'样 件.dxf','BAD')
            assert len(caxa_extract_dxf('样 件.dxf',r['sha256'],handles=sel)['spec']['sheets'][0]['entities'])==6
            assert Path(path).read_bytes()==old
            for f in ['../x.dxf','C:bad.dxf','x.dxf:ads','CON.dxf']:reject(caxa_inspect_dxf,f)
            assert 'page-01.eap' in audit['sha256']
    reject(caxa_export,d,d.digest())
    os.environ['CAXA_MCP_MODE']='sandbox_write'
    reject(caxa_export,d,'bad')
    def change(a,**kw):return edit(d,[Edit(action=a,ids=['H0_0'],**kw)])
    for a,kw in [('move',dict(delta=(2,0))),('rotate',dict(origin=(180,130),value=30)),('scale',dict(value=1.1)),('mirror_x',dict(origin=(0,130))),('mirror_y',dict(origin=(180,0))),('array',dict(delta=(2,0),count=3,name='q')),('radius',dict(value=2)),('layer',dict(name='AUX')),('delete',{})]:
        assert change(a,**kw).digest()!=d.digest()
    reject(change,'move',delta=(2000,0))
    reject(plate,diameter=32)
    reject(DrawingSpec,**(caxa_example()|{'units':'inch'}))
    b=caxa_example('assembly')
    b['parts'][0]['qty']=3
    reject(DrawingSpec,**b)
    b=caxa_example('electrical')
    b['nets'][0]['terminals'][1]='X1:2'
    reject(DrawingSpec,**b)
    from checks import Link
    assert stack([Link(id='b',nominal=20,lower=0,upper=.02),Link(id='s',nominal=20,lower=-.02,upper=-.01,sign=-1)],.01,.04)['within_limits']
    holes=[e.id for e in d.sheets[0].entities if e.type=='circle']
    r=contour(d,'S1','plate',holes,5,7850)
    assert abs(r['area_mm2']-plate()['net_area_mm2'])<1e-6
    reject(contour,change('move',delta=(65,0)),'S1','plate',holes)
    doc=ezdxf.readfile(path)
    doc.modelspace().query('CIRCLE').first.dxf.radius=7
    doc.saveas(Path(tmp)/'new.dxf')
    assert sel[0] in dxf_diff('样 件.dxf','new.dxf')['handles']['changed']
    print('PASS')
