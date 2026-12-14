import math
from collections import Counter
from core import DrawingSpec,Entity,check,Pt,ID,Strict,Field,Literal

class Edit(Strict):
    action:Literal['move','rotate','scale','mirror_x','mirror_y','copy','array','delete','layer','replace_text','radius','add','replace']
    ids:list[ID]=Field(default_factory=list,max_length=2000)
    origin:Pt=(0,0)
    delta:Pt=(0,0)
    value:float=0
    count:int=Field(default=1,ge=1,le=100)
    name:str=''
    entity:Entity|None=None

def edit(spec,ops):
    data=spec.model_dump()
    check(0<len(ops)<=100,'edit count')
    budget=50000
    for op in ops:
        a=op.action
        keys=set(op.ids)
        locked={k for k,v in spec.layers.items() if v.locked}
        check(not any(e['id'] in keys and e['layer'] in locked for s in data['sheets'] for e in s['entities']),'locked layer')
        check(not (op.entity and op.entity.layer in locked or a=='layer' and op.name in locked),'locked destination')
        if data['wiring']:
            for sheet in data['sheets']:
                bodies={e['id'] for e in sheet['entities']}
                shifts={}
                for device in data['devices']:
                    if device['body'] not in keys & bodies:continue
                    check(a in ('move','layer'),'wired devices support group move or layer change only')
                    if a=='move':
                        for port in device['ports']:
                            k=device['tag']+':'+port
                            anchors=data['wiring']['anchors']
                            check(k in anchors,'missing terminal '+k)
                            anchor=tuple(anchors[k])
                            dest=(anchor[0]+op.delta[0],anchor[1]+op.delta[1])
                            anchors[k]=shifts[anchor]=dest
                for wire in sheet['entities']:
                    if shifts and wire['layer']=='WIRE' and wire['id'] not in keys:
                        check('WIRE' not in locked or not any(tuple(p) in shifts for p in wire['points']),'wire locked')
                        wire['points']=[shifts.get(tuple(p),p) for p in wire['points']]
        if a=='add':
            sheet=next((s for s in data['sheets'] if s['id']==op.name),None)
            check(sheet and op.entity and not keys,'add needs sheet name and entity')
            sheet['entities'].append(op.entity.model_dump())
        else:
            check(keys and len(keys)==len(op.ids),'select distinct ids')
            for s in data['sheets']:
                out=[]
                for e in s['entities']:
                    if e['id'] not in keys:
                        out.append(e)
                        continue
                    keys.remove(e['id'])
                    if a=='delete':continue
                    if a=='replace':
                        check(op.entity and op.entity.id==e['id'],'replace needs matching entity')
                        out.append(op.entity.model_dump())
                        continue
                    if a in ('array','copy'):
                        n=op.count if a=='array' else 1
                        check(op.name and op.delta!=(0,0),'copy needs prefix and delta')
                        budget-=n*len(e['points'])
                        check(budget>=0,'copy budget')
                        for i in range(1,n+1):
                            out.append(dict(e,id=f"{op.name}{i}_{e['id']}",points=[(x+i*op.delta[0],y+i*op.delta[1]) for x,y in e['points']]))
                    elif a=='layer':e['layer']=op.name
                    elif a=='replace_text':e['text']=op.name
                    elif a=='radius':e['radius']=op.value
                    else:
                        ox,oy=op.origin
                        angle=op.value if a=='rotate' else 0
                        f=op.value if a=='scale' else 1
                        check(0<f<=100,'scale')
                        if angle and e['type']=='rectangle':
                            e['points']=Entity.model_validate(e).vertices()
                            e.update(type='polyline',closed=True)
                        if e['text']:
                            if a.startswith('mirror'):raise ValueError('mirroring text requires explicit replacement')
                            e['rotation']=(e['rotation']+angle)%360
                        u,v=math.cos(math.radians(angle)),math.sin(math.radians(angle))
                        def transform(p):
                            x=(p[0]-ox)*f*(-1 if a=='mirror_y' else 1)
                            y=(p[1]-oy)*f*(-1 if a=='mirror_x' else 1)
                            return (ox+x*u-y*v+(op.delta[0] if a=='move' else 0),oy+x*v+y*u+(op.delta[1] if a=='move' else 0))
                        e['points']=list(map(transform,e['points']))
                        if e['radius']:e['radius']*=f
                        if e['angles']:
                            b,c=e['angles']
                            if a.startswith('mirror'):
                                z=180 if a=='mirror_y' else 0
                                b,c=z-c,z-b
                            e['angles']=((b+angle)%360,(c+angle)%360)
                        if e['text']:e['height']*=f
                        if e['type']=='aligned':e['offset']*=(-f if a.startswith('mirror') else f)
                    out.append(e)
                s['entities']=out
            check(not keys,'missing ids '+str(sorted(keys)[:5]))
        check(sum(len(s['entities']) for s in data['sheets'])<=20000,'entity budget')
    return DrawingSpec.model_validate(data)

def diff(before,after):
    def idx(d):return {e.id:(s.id,e) for s in d.sheets for e in s.entities}
    a,b=idx(before),idx(after)
    def meta(d):
        return dict(d.model_dump(exclude={'sheets'}),sheets=[s.model_dump(exclude={'entities'})|{'order':[e.id for e in s.entities]} for s in d.sheets])
    x,y=meta(before),meta(after)
    return dict(added=sorted(b.keys()-a.keys()),removed=sorted(a.keys()-b.keys()),
        changed={k:[j for j,v in a[k][1].model_dump().items() if b[k][1].model_dump()[j]!=v]+(['sheet'] if a[k][0]!=b[k][0] else []) for k in sorted(a.keys()&b.keys()) if a[k]!=b[k]},
        metadata=[k for k in x if x[k]!=y[k]])

def review(spec):
    import shapely as sh
    pages=[]
    issues=[]
    for s in spec.sheets:
        seen={}
        paths=[]
        names=[]
        labels=[]
        total=0
        for e in s.entities:
            p=e.vertices()
            if e.type in ('line','rectangle','polyline','arc','circle'):
                total+=e.measure()['length']
            if e.closed or e.type in ('rectangle','hatch'):
                check(sh.Polygon(p).is_valid,'invalid contour '+e.id)
            if e.type=='text':
                labels.append((e.id,sh.Polygon(e.text_corners())))
            if e.type in ('line','polyline','rectangle'):
                path=sh.LineString(p+p[:int(e.closed or e.type=='rectangle')])
                if not path.is_simple:issues.append(['self_intersection',e.id])
                key=path.normalize().wkb
                if e.layer=='WIRE':
                    paths.append(path)
                    names.append(e.id)
            else:key=(e.type,tuple(e.points),e.radius,e.angles,e.text,e.offset,e.height,e.rotation,e.alignment,e.width_factor)
            if key in seen:issues.append(['duplicate',seen[key],e.id])
            seen[key]=e.id
        for group,tag in [(list(zip(names,paths)),'wire_contact_review'),(labels,'label_overlap')]:
            if not group:continue
            tree=sh.STRtree([g for _,g in group])
            for i,(name,g) in enumerate(group):
                if len(issues)>=100:break
                for j in tree.query(g,predicate='intersects'):
                    if j>i and (tag=='label_overlap' or not g.touches(group[j][1])):
                        issues.append([tag,name,group[j][0]])
                        if len(issues)>=100:break
        pages.append(dict(id=s.id,block_count=len(s.inserts),size_mm=s.size(),types=dict(Counter(e.type for e in s.entities)),layers=dict(Counter(e.layer for e in s.entities)),curve_sum_mm=round(total,4)))
    from wiring import trace
    return dict(wiring=trace(spec),digest=spec.digest(),pages=pages,issues=issues[:100],limit_reached=len(issues)>=100,scope='2D screening only. See wiring status for connectivity.')
