"""Parametric construction helpers returning editable entities."""
import math
from typing import Literal
from core import DrawingSpec,Pt,ID,check,Entity
from engineering import review

def corner(spec:DrawingSpec,first:ID,second:ID,new_id:ID,amount:float,mode:Literal['fillet','chamfer']='fillet')->dict:
    """Trim two lines meeting at one endpoint. amount is fillet radius or equal chamfer setback in mm."""
    check(math.isfinite(amount) and amount>0 and first!=second,'positive finite amount and distinct ids')
    data=spec.model_dump()
    pairs=[(s['id'],e) for s in data['sheets'] for e in s['entities'] if e['id'] in (first,second)]
    check(len(pairs)==2 and pairs[0][0]==pairs[1][0],'two lines on one sheet')
    a,b=[e for _,e in pairs]
    for e in (a,b):
        layer=spec.layers.get(e['layer'])
        check(e['type']=='line' and e['layer']!='WIRE' and not(layer and layer.locked),'unlocked non-wire lines only')
    common=set(a['points'])&set(b['points'])
    check(len(common)==1,'lines must share one exact endpoint')
    x,y=common.pop()
    def vector(e):
        j=e['points'].index((x,y))
        u,v=e['points'][1-j]
        length=math.hypot(u-x,v-y)
        return (u-x)/length,(v-y)/length,length,j
    u,v,l,i=vector(a)
    p,q,k,j=vector(b)
    angle=math.acos(max(-1,min(1,u*p+v*q)))
    check(1e-6<angle<math.pi-1e-6,'collinear corner')
    d=amount/math.tan(angle/2) if mode=='fillet' else amount
    check(d<min(l,k),'corner exceeds available length')
    left=(x+d*u,y+d*v)
    right=(x+d*p,y+d*q)
    a['points'][i],b['points'][j]=left,right
    if mode=='fillet':
        f=amount/math.sin(angle)
        cx,cy=x+f*(u+p),y+f*(v+q)
        s,t=[math.degrees(math.atan2(py-cy,px-cx))%360 for px,py in (left,right)]
        if (t-s)%360>180:s,t=t,s
        new=dict(type='arc',points=[(cx,cy)],radius=amount,angles=(s,t))
    else:new=dict(type='line',points=[left,right])
    next(s for s in data['sheets'] if s['id']==pairs[0][0])['entities'].append(dict(id=new_id,layer=a['layer'],**new))
    out=DrawingSpec(**data)
    return dict(spec=out.model_dump(exclude_defaults=True),plan=review(out))

def pattern(spec:DrawingSpec,ids:list[ID],center:Pt,count:int,step_degrees:float,prefix:ID)->dict:
    """Create a polar array. Count includes original. For a full circle use step 360/count."""
    from engineering import Edit,edit
    check(2<=count<=50 and 0<abs(step_degrees)*(count-1)<360,'invalid angular span')
    check(len(set(ids))==len(ids) and ids,'unique selection')
    selected={e.id:(s.id,e) for s in spec.sheets for e in s.entities if e.id in ids}
    check(len(selected)==len(ids) and len({s for s,_ in selected.values()})==1,'one sheet only')
    check(all(e.layer!='WIRE' and not(spec.layers.get(e.layer) and spec.layers[e.layer].locked) for _,e in selected.values()),'no wires or locked entities')
    check(sum(len(e.points) for _,e in selected.values())*count<=20000,'array budget')
    data=spec.model_dump()
    target=next(s for s in data['sheets'] if s['id']==selected[ids[0]][0])
    for n in range(1,count):
        for _,e in selected.values():
            target['entities'].append(dict(e.model_dump(),id=f'{prefix}{n}_{e.id}'))
    # Rotate intermediate copies within a single validated edit transaction.
    out=edit(DrawingSpec(**data),[Edit(action='rotate',ids=[f'{prefix}{n}_{i}' for i in ids],origin=center,value=n*step_degrees) for n in range(1,count)])
    return dict(spec=out.model_dump(exclude_defaults=True),plan=review(out))
