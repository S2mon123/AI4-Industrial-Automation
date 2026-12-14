import csv, hashlib, json, os, tempfile, uuid, threading
from pathlib import Path
import ezdxf
from core import LAYERS,check

lock=threading.Lock()

def plot(doc,ax):
    from ezdxf.addons.drawing import Frontend, RenderContext, config
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    policy=config.Configuration(background_policy=config.BackgroundPolicy.WHITE,color_policy=config.ColorPolicy.BLACK)
    Frontend(RenderContext(doc),MatplotlibBackend(ax,adjust_figure=False),config=policy).draw_layout(doc.modelspace(),finalize=True)

def draw(spec,s,index,path):
    w,h=s.size()
    doc=ezdxf.new('R2010',units=4)
    m=doc.modelspace()
    doc.styles.add('EA',font='simhei.ttf')
    doc.styles.get('Standard').dxf.font='arial.ttf'
    for name,pat in [('EA_CENTER',[24,14,-3,4,-3]),('EA_DASH',[9,6,-3])]:
        doc.linetypes.add(name,pattern=pat)
    for name in sorted(set(LAYERS)|{e.layer for e in s.entities}):
        if name=='0':continue
        color,lw=LAYERS.get(name,(7,25))
        doc.layers.add(name,color=color,lineweight=lw,linetype={'CENTER':'EA_CENTER','HIDDEN':'EA_DASH'}.get(name,'Continuous'))
    frame=dict(layer='FRAME')
    m.add_lwpolyline([(8,8),(w-8,8),(w-8,h-8),(8,h-8)],close=True,dxfattribs=frame)
    m.add_line((8,24),(w-8,24),dxfattribs=frame)
    m.add_line((w-66,8),(w-66,24),dxfattribs=frame)
    for x,t in [(13,spec.title),(w-61,f'{s.paper}   1:1   {index}/{len(spec.sheets)}')]:
        m.add_text(t,height=3.2,dxfattribs=dict(style='EA',**frame)).set_placement((x,14))
    handles={}
    for e in s.entities:
        p=e.vertices()
        a=dict(layer=e.layer)
        match e.type:
            case 'line': obj=m.add_line(*p,dxfattribs=a)
            case 'circle': obj=m.add_circle(p[0],e.radius,dxfattribs=a)
            case 'arc': obj=m.add_arc(p[0],e.radius,*e.angles,dxfattribs=a)
            case 'point': obj=m.add_point(p[0],dxfattribs=a)
            case 'rectangle'|'polyline': obj=m.add_lwpolyline(p,close=e.closed or e.type=='rectangle',dxfattribs=a)
            case 'text': obj=m.add_text(e.text,height=e.height,dxfattribs=dict(style='EA',**a)).set_placement(p[0])
            case 'hatch':
                obj=m.add_hatch(color=256,dxfattribs=a)
                obj.set_pattern_fill('ANSI31',scale=1,color=256)
                obj.paths.add_polyline_path(p,is_closed=True)
            case 'aligned':
                dim=m.add_aligned_dim(*p,distance=e.offset,override={'dimtxt':3,'dimasz':2.5,'dimdec':2},dxfattribs=a)
                dim.render()
                obj=dim.dimension
        handles[e.id]=(obj.dxf.handle,obj.dxftype(),e.layer)
    from ezdxf import zoom
    zoom.extents(m)
    if path is None:return doc,handles
    doc.saveas(path)
    reopened=ezdxf.readfile(path)
    audit=reopened.audit()
    check(not audit.errors and not audit.fixes,'DXF audit')
    for key,(handle,t,layer) in handles.items():
        ent=reopened.entitydb[handle]
        check(ent.dxftype()==t and ent.dxf.layer==layer,key+' readback mismatch')
    return reopened,handles

def table(path,header,rows):
    with path.open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(header)
        for row in rows:
            writer.writerow(["'"+v if isinstance(v,str) and v.startswith(('=','-','+','@')) else v for v in row])

def export(spec,root):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_pdf import PdfPages
    from wiring import trace
    wiring=trace(spec)
    check(wiring['status']!='FAIL','wiring errors '+str(wiring['errors'][:5]))
    with lock,tempfile.TemporaryDirectory(dir=root) as tmp:
        out=Path(tmp)/'bundle'
        out.mkdir()
        (out/'drawing.json').write_text(spec.model_dump_json(indent=2),encoding='utf8')
        mapping={}
        pages={e.id:s.id for s in spec.sheets for e in s.entities}
        with PdfPages(out/'review.pdf') as pdf:
            for i,s in enumerate(spec.sheets,1):
                name=f'page-{i:02}.dxf'
                doc,mapping[name]=draw(spec,s,i,out/name)
                from native_plan import stream
                plan=stream(spec,s,i)
                if plan:(out/f'page-{i:02}.eap').write_text(plan,encoding='ascii')
                w,h=s.size()
                fig=Figure(figsize=(w/25.4,h/25.4))
                ax=fig.add_axes([0,0,1,1])
                plot(doc,ax)
                ax.set(xlim=(0,w),ylim=(0,h),aspect='equal')
                ax.axis('off')
                pdf.savefig(fig)
                fig.clear()
        if spec.parts:
            table(out/'bom.csv',['code','name','material','qty','labels'],((p.code,p.name,p.material,p.qty,' '.join(p.balloons)) for p in spec.parts))
        if wiring['status']=='PASS':
            table(out/'wires.csv',['number','page','id','net'],((w['number'],w['page'],w['id'],w['nets'][0]) for w in wiring['wires']))
        if spec.devices:
            nets={t:n.name for n in spec.nets for t in n.terminals}
            table(out/'terminals.csv',['page','device','port','net'],((pages[d.body],d.tag,t,nets[d.tag+':'+t]) for d in spec.devices for t in d.ports))
            table(out/'nets.csv',['net','terminals'],((n.name,' '.join(n.terminals)) for n in spec.nets))
        (out/'checks.json').write_text(json.dumps(__import__('engineering').review(spec),indent=2),encoding='utf8')
        result=dict(route='DXF_IMPORT',native='BLOCKED',digest=spec.digest(),handles=mapping,
                    sha256={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in out.iterdir()})
        (out/'audit.json').write_text(json.dumps(result,indent=2),encoding='utf8')
        dest=root/('EA-'+uuid.uuid4().hex)
        out.rename(dest)
        return dict(directory=str(dest),files=list(result['sha256'])+['audit.json'],digest=spec.digest(),route=result['route'])
