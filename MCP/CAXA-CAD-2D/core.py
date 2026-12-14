import math, hashlib, json
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, model_validator

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False, str_strip_whitespace=True)

ID = Annotated[str, Field(pattern=r'^[A-Za-z0-9_][A-Za-z0-9_.-]{0,47}$')]
Label = Annotated[str, Field(min_length=1,max_length=80,pattern=r'^[^\x00-\x1f]+$')]
Pt = tuple[float,float]
PAPER = dict(A4=(297,210), A3=(420,297), A2=(594,420), A1=(841,594), A0=(1189,841))
LAYERS = dict(OUTLINE=(7,50), CENTER=(1,18), HIDDEN=(3,25), DIM=(4,25), NOTE=(2,25), WIRE=(5,25), FRAME=(7,35))

def check(ok,msg):
    if not ok:
        raise ValueError(msg)

def unique(values):
    seen=set()
    for x in values:
        check(x not in seen,f'duplicate {x}')
        seen.add(x)
    return seen

class Entity(Strict):
    id: ID
    type: Literal['line','circle','arc','polyline','rectangle','text','aligned','hatch','point']
    points: list[Pt] = Field(min_length=1,max_length=256)
    layer: Annotated[str, Field(pattern=r'^[\p{L}0-9_][\p{L}0-9_. -]{0,63}$')]='OUTLINE'
    radius: float|None=Field(None,gt=0)
    angles: Pt|None=None
    text: Label|None=None
    height: float=Field(4,gt=0,le=50)
    offset: float=Field(12,ge=-200,le=200)
    closed: bool=False

    @model_validator(mode='after')
    def valid(self):
        t,p=self.type,self.points
        n=dict(line=2,rectangle=2,aligned=2)
        check(len(p)>=3 if t=='hatch' or (t=='polyline' and self.closed) else len(p)>=2 if t=='polyline' else len(p)==n.get(t,1),self.id+' point count')
        check(all(a!=b for a,b in zip(p,p[1:])),self.id+' zero edge')
        check((self.radius is not None)==(t in ('circle','arc')),self.id+' radius')
        check((self.angles is not None)==(t=='arc'),self.id+' angles')
        if self.angles:
            a,b=self.angles
            check(max(abs(a),abs(b))<=360 and (a-b)%360!=0,'arc sweep')
        check((self.text is not None)==(t=='text'),self.id+' text')
        if t=='rectangle':
            check(all(a!=b for a,b in zip(*p)),'flat rectangle')
        if t=='aligned':
            check(abs(self.offset)>=4,'dimension clearance')
        check(not self.closed or t=='polyline','closed requires polyline')
        return self

    def vertices(self):
        if self.type=='rectangle':
            (x,y),(u,v)=self.points
            return [(x,y),(u,y),(u,v),(x,v)]
        return self.points

    def bounds(self):
        p=self.vertices()
        x,y=p[0]
        if self.radius:
            r=self.radius
            return [(x-r,y-r),(x+r,y+r)]
        if self.text:
            return [(x,y-self.height*.4),(x+self.height*1.5*len(self.text),y+self.height)]
        if self.type=='aligned':
            u,v=p[1]
            f=self.offset/math.dist(*p)
            return p+[(i+(y-v)*f,j+(u-x)*f) for i,j in p]
        return p

    def measure(self):
        p=self.vertices()
        if self.radius:
            f=1 if not self.angles else (self.angles[1]-self.angles[0])%360/360
            return dict(length=math.tau*self.radius*f,area=None if self.angles else math.pi*self.radius**2)
        loop=self.closed or self.type in ('rectangle','hatch')
        edges=list(zip(p,p[1:]+p[:int(loop)]))
        return dict(length=sum(math.dist(a,b) for a,b in edges),area=abs(sum(x*v-y*u for (x,y),(u,v) in edges))/2 if loop else None)

class Sheet(Strict):
    id: ID
    paper: Literal['A0','A1','A2','A3','A4']='A3'
    portrait: bool=False
    entities:list[Entity]=Field(min_length=1,max_length=2000)
    def size(self):
        return PAPER[self.paper][::-1] if self.portrait else PAPER[self.paper]

class Part(Strict):
    code:ID
    name:Label
    material:Label
    qty:int=Field(gt=0,strict=True)
    balloons:list[ID]=Field(min_length=1,max_length=2000)

class Device(Strict):
    tag:ID
    body:ID
    ports:list[ID]=Field(min_length=1,max_length=64)

class Net(Strict):
    name:ID
    terminals:list[str]=Field(min_length=2,max_length=128)

class CrossLink(Strict):
    a:ID
    b:ID
    start:Pt
    end:Pt

class Wiring(Strict):
    anchors:dict[str,Pt]=Field(max_length=2000)
    links:list[CrossLink]=Field(default_factory=list,max_length=500)

class DrawingSpec(Strict):
    wiring:Wiring|None=None
    version:Literal['1']='1'
    units:Literal['mm']='mm'
    title:Label
    sheets:list[Sheet]=Field(min_length=1,max_length=12)
    parts:list[Part]=Field(default_factory=list,max_length=500)
    devices:list[Device]=Field(default_factory=list,max_length=500)
    nets:list[Net]=Field(default_factory=list,max_length=1000)

    @model_validator(mode='after')
    def valid(self):
        unique(s.id.lower() for s in self.sheets)
        all_e=[e for s in self.sheets for e in s.entities]
        check(sum(len(e.points) for e in all_e)<=20000,'point budget')
        unique(e.id for e in all_e)
        ids={e.id:e for e in all_e}
        check(not any(e.layer.lower()=='defpoints' for e in all_e),'reserved layer')
        unique(k.lower() for k in set(LAYERS)|{e.layer for e in all_e})
        for s in self.sheets:
            w,h=s.size()
            check(len(self.title)*5<=w-75,'title too long')
            for e in s.entities:
                check(all(12<=x<=w-12 and 30<=y<=h-12 for x,y in e.bounds()),e.id+' out of sheet or title area')
                if e.measure()['area'] is not None:
                    check(e.measure()['area']>0,e.id+' zero area')
        unique(p.code for p in self.parts)
        unique(b for p in self.parts for b in p.balloons)
        for p in self.parts:
            check(p.qty==len(p.balloons) and all(b in ids and ids[b].text==p.code for b in p.balloons),'BOM mismatch '+p.code)
        unique(d.tag for d in self.devices)
        unique(d.body for d in self.devices)
        check(all(d.body in ids for d in self.devices),'unknown device body')
        ports=unique(d.tag+':'+t for d in self.devices for t in d.ports)
        unique(n.name for n in self.nets)
        used=unique(t for n in self.nets for t in n.terminals)
        check(ports==used,'open or unknown terminals '+str(sorted(ports^used)[:8]))
        return self

    def digest(self):
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()
