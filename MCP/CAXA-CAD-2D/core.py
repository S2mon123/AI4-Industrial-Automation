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
    alignment: Literal['LEFT','CENTER','RIGHT','TOP_LEFT','TOP_CENTER','TOP_RIGHT','MIDDLE_LEFT','MIDDLE_CENTER','MIDDLE_RIGHT','BOTTOM_LEFT','BOTTOM_CENTER','BOTTOM_RIGHT']='LEFT'
    rotation:float=Field(0,ge=-360,le=360)
    width_factor:float=Field(1,ge=.1,le=5)
    font:Literal['simhei.ttf','simsun.ttc','arial.ttf','tahoma.ttf']='simhei.ttf'
    stroke_mm:float=Field(0,ge=0,le=10)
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
        if t!='text':
            check(self.alignment=='LEFT' and not self.rotation and self.width_factor==1 and self.font=='simhei.ttf','text properties on non-text')
        if self.stroke_mm:check(t in ('polyline','rectangle'),'width requires polyline')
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
            corners=self.text_corners()
            return [tuple(map(min,zip(*corners))),tuple(map(max,zip(*corners)))]
        if self.type=='aligned':
            u,v=p[1]
            f=self.offset/math.dist(*p)
            return p+[(i+(y-v)*f,j+(u-x)*f) for i,j in p]
        return p

    def text_corners(self):
        x,y=self.points[0]
        h=self.height
        w=h*self.width_factor*sum(1.45 if ord(k)>127 else 1.05 for k in self.text)
        left=-w*(1 if self.alignment.endswith('RIGHT') else .5 if self.alignment.endswith('CENTER') else 0)
        top=h*(0 if self.alignment.startswith('TOP') else .5 if self.alignment.startswith('MIDDLE') else 1)
        theta=math.radians(self.rotation)
        c,s=math.cos(theta),math.sin(theta)
        return [(x+c*i-s*j,y+s*i+c*j) for i,j in ((left,top),(left+w,top),(left+w,top-1.35*h),(left,top-1.35*h))]

    def measure(self):
        p=self.vertices()
        if self.radius:
            f=1 if not self.angles else (self.angles[1]-self.angles[0])%360/360
            return dict(length=math.tau*self.radius*f,area=None if self.angles else math.pi*self.radius**2)
        loop=self.closed or self.type in ('rectangle','hatch')
        edges=list(zip(p,p[1:]+p[:int(loop)]))
        return dict(length=sum(math.dist(a,b) for a,b in edges),area=abs(sum(x*v-y*u for (x,y),(u,v) in edges))/2 if loop else None)

class Attribute(Strict):
    tag:ID
    position:Pt
    default:Label
    height:float=Field(3,gt=0,le=50)

class Definition(Strict):
    name:ID
    geometry:list[Entity]=Field(min_length=1,max_length=250)
    attributes:list[Attribute]=Field(default_factory=list,max_length=32)

    @model_validator(mode='after')
    def validate_geometry(self):
        unique(a.tag.upper() for a in self.attributes)
        unique(e.id for e in self.geometry)
        for e in self.geometry:
            check(e.type in ('line','circle','arc','rectangle','polyline','text','point'),'unsupported block geometry')
            check(e.layer in ('OUTLINE','0'),'block geometry inherits insert layer')
        return self

class Placement(Strict):
    id:ID
    name:ID
    point:Pt
    layer:ID='SYMBOL'
    rotation:float=Field(default=0,ge=-360,le=360)
    scale:float=Field(default=1,gt=0,le=100)
    values:dict[ID,Label]=Field(default_factory=dict,max_length=32)

    def world(self,x,y):
        a=math.radians(self.rotation)
        return (self.point[0]+self.scale*(x*math.cos(a)-y*math.sin(a)),self.point[1]+self.scale*(x*math.sin(a)+y*math.cos(a)))

def validate_blocks(spec):
    unique(d.name.casefold() for d in spec.blocks)
    defs={d.name:d for d in spec.blocks}
    unique([e.id for s in spec.sheets for e in s.entities]+[p.id for s in spec.sheets for p in s.inserts])
    budget=0
    for s in spec.sheets:
        w,h=s.size()
        for p in s.inserts:
            check(p.name in defs,'undefined block '+p.name)
            check(p.layer.lower() not in ('wire','junction','defpoints','frame'),'reserved insert layer')
            d=defs[p.name]
            budget+=sum(len(e.points) for e in d.geometry)+len(d.attributes)
            check(budget<=40000,'expanded block limit')
            check(set(p.values)<={a.tag for a in d.attributes},'unknown attribute')
            pts=[xy for e in d.geometry for xy in e.bounds()]
            for a in d.attributes:
                x,y=a.position
                pts.extend([(x,y),(x+len(p.values.get(a.tag,a.default))*1.45*a.height,y+a.height)])
            for x,y in pts:
                u,v=p.world(x,y)
                check(12<=u<=w-12 and 30<=v<=h-12,'insert out of bounds '+p.id)

class Sheet(Strict):
    inserts:list['Placement']=Field(default_factory=list,max_length=500)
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

class Layer(Strict):
    color:int=Field(7,ge=1,le=255)
    weight:int=Field(25,ge=0,le=211)
    pattern:Literal['Continuous','EA_CENTER','EA_DASH']='Continuous'
    visible:bool=True
    printable:bool=True
    locked:bool=False

class DrawingSpec(Strict):
    blocks:list['Definition']=Field(default_factory=list,max_length=100)
    layers:dict[Annotated[str,Field(pattern=r'^[\p{L}0-9_][\p{L}0-9_. -]{0,63}$')],Layer]=Field(default_factory=dict,max_length=128)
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
        validate_blocks(self)
        unique(s.id.lower() for s in self.sheets)
        all_e=[e for s in self.sheets for e in s.entities]
        check(sum(len(e.points) for e in all_e)<=20000,'point budget')
        unique(e.id for e in all_e)
        ids={e.id:e for e in all_e}
        check(not any(e.layer.lower()=='defpoints' for e in all_e),'reserved layer')
        from ezdxf.lldxf.const import VALID_DXF_LINEWEIGHTS
        check(all(l.weight in VALID_DXF_LINEWEIGHTS for l in self.layers.values()),'unsupported DXF lineweight')
        check(all(n.lower() not in ('defpoints','frame') for n in self.layers),'reserved layer')
        unique(k.lower() for k in set(LAYERS)|set(self.layers)|{p.layer for s in self.sheets for p in s.inserts}|{e.layer for e in all_e})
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
