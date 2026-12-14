from core import DrawingSpec,check,Strict,Field,ID,Label,Pt
from engineering import review
from typing import Literal

class Item(Strict):
    code:ID
    name:Label
    material:Label
    labels:list[ID]=Field(min_length=1,max_length=100)

def schedule(spec:DrawingSpec,items:list[Item]|None=None)->dict:
    """Rebuild EA_BOM sheets and circular labels from rows. labels are existing text IDs. Quantity follows label count. Reserved EA_BOM_ and EA_RING_ prefixes."""
    d=spec.model_dump()
    d['sheets']=[s for s in d['sheets'] if not s['id'].startswith('EA_BOM_')]
    if items is not None:
        d['parts']=[dict(code=p.code,name=p.name,material=p.material,qty=len(p.labels),balloons=p.labels) for p in items]
    rows=d['parts']
    check(rows,'empty BOM')
    refs={b:p['code'] for p in rows for b in p['balloons']}
    for s in d['sheets']:
        es=[e for e in s['entities'] if not e['id'].startswith('EA_RING_')]
        s['entities']=es
        for e in es[:]:
            if e['id'] in refs:
                check(e['type']=='text' and len(refs[e['id']])<=8,'balloon needs short code and text')
                e['text']=refs[e['id']]
                x,y=e['points'][0]
                es.append(dict(id='EA_RING_'+e['id'],type='circle',layer='NOTE',points=[(x+len(e['text'])*e['height']*.36,y+e['height']/2)],radius=max(7,len(e['text'])*e['height']*.52)))
    for i in range(0,len(rows),14):
        es=[]
        def add(t,p,**kw):es.append(dict(id=f'EA_ROW_{i}_{len(es)}',type=t,points=p,layer='NOTE',**kw))
        add('text',[(32,264)],text='装配明细表',height=6)
        xs=[32,98,210,308,350,388]
        block=rows[i:i+14]
        for x in xs:add('line',[(x,250),(x,250-14*(len(block)+1))])
        for j in range(len(block)+2):
            y=250-j*14
            add('line',[(32,y),(388,y)])
        data=[['代号','名称','材料','数量','序号']]+[[p['code'],p['name'],p['material'],str(p['qty']),str(n)] for n,p in enumerate(block,i+1)]
        for j,row in enumerate(data):
            for col,v in enumerate(row):
                check(len(v)*5<=xs[col+1]-xs[col]-6,'BOM cell too long '+v)
                add('text',[(xs[col]+3,241-j*14)],text=v,height=3.3)
        d['sheets'].append(dict(id=f'EA_BOM_{i//14+1}',entities=es))
    new=DrawingSpec(**d)
    return dict(spec=new.model_dump(exclude_defaults=True),plan=review(new))

class Callout(Strict):
    id:ID
    target:ID
    anchor:Pt
    kind:Literal['datum','surface','tolerance','thread','note']
    value:Label
    reference:ID|None=None

def annotate(spec:DrawingSpec,sheet:str,notes:list[Callout])->dict:
    """Add graphical review leaders for datum, surface, thread, note and tolerance. Supply actual engineering values. No semantic GD&T or standard validation."""
    d=spec.model_dump()
    s=next((s for s in d['sheets'] if s['id']==sheet),None)
    check(s and 0<len(notes)<=100,'sheet or note count')
    entities=s['entities']
    src={e.id:e for p in spec.sheets if p.id==sheet for e in p.entities}
    datums={n.id:n.value for n in notes if n.kind=='datum'}
    for n in notes:
        check(n.target in src,'unknown target')
        e=src[n.target]
        x,y=n.anchor
        a,b=e.points[0]
        if e.radius:
            import math
            dx,dy=x-a,y-b
            r=math.hypot(dx,dy)
            check(r>0 and e.type=='circle','circular anchor')
            a,b=a+dx*e.radius/r,b+dy*e.radius/r
        def add(k,t,p,**kw):entities.append(dict(id=n.id+'_'+k,type=t,points=p,layer='NOTE',**kw))
        add('lead','line',[(a,b),(x,y)])
        v=n.value
        if n.kind=='surface':
            add('mark','polyline',[(x-2,y+3),(x,y),(x+5,y+9),(x+12,y+9)])
            x+=6
        if n.kind=='tolerance':
            check(n.reference in datums,'missing datum')
            v+=' | '+datums[n.reference]
        if n.kind in ('datum','tolerance'):
            add('frame','rectangle',[(x,y-5),(x+6+len(v)*4.7,y+5)])
        add('label','text',[(x+2,y-1.5)],text=v,height=3.3)
    new=DrawingSpec(**d)
    return dict(spec=new.model_dump(exclude_defaults=True),plan=review(new),warning='Static graphical annotations. Recheck leaders after edits.')
