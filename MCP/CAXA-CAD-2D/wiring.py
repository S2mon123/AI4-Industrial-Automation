from collections import defaultdict
import shapely as sh
from core import DrawingSpec,check

def trace(spec:DrawingSpec)->dict:
    """Trace WIRE lines across sheets using explicit terminal anchors, junctions and paired links. Return opens, shorts and unconnected ends."""
    if not spec.wiring:return dict(status='NOT_CONFIGURED',errors=[])
    cfg=spec.wiring
    page={e.id:s.id for s in spec.sheets for e in s.entities}
    bodies={e.id:e for s in spec.sheets for e in s.entities}
    terminals={d.tag+':'+t:d.body for d in spec.devices for t in d.ports}
    check(set(terminals)==set(cfg.anchors),'anchor/port mismatch')
    edges={}
    pins={}
    errors=[]
    parent={}
    def root(x):
        parent.setdefault(x,x)
        while parent[x]!=x:
            parent[x]=parent[parent[x]]
            x=parent[x]
        return x
    def join(x,y):parent[root(x)]=root(y)
    def key(s,p):return (s,*p)
    for t,b in terminals.items():
        e=bodies[b]
        q=cfg.anchors[t]
        check(e.type=='rectangle' and sh.Polygon(e.vertices()).boundary.covers(sh.Point(q)),t+' must touch rectangular body')
        k=key(page[b],q)
        check(k not in pins,'coincident terminals')
        pins[k]=t
    links=set()
    for l in cfg.links:
        check(l.a!=l.b,'link requires distinct sheets')
        a,b=key(l.a,l.start),key(l.b,l.end)
        check(not {a,b}&(set(pins)|links),'duplicate link endpoint')
        links.update([a,b])
        join(a,b)
    degree=defaultdict(int)
    junctions=set()
    for s in spec.sheets:
        for e in s.entities:
            if e.layer=='JUNCTION':
                check(e.type=='circle','junction must be circle')
                junctions.add(key(s.id,e.points[0]))
            if e.layer!='WIRE':continue
            check(e.type=='line','split wires into straight line segments')
            a,b=[key(s.id,p) for p in e.points]
            edges[e.id]=(a,b)
            degree[a]+=1
            degree[b]+=1
            join(a,b)
    check(len(edges)<=2000,'wire budget')
    for k in (set(pins)|links|junctions)-degree.keys():errors.append(['unwired',pins.get(k,str(k))])
    for k,n in degree.items():
        if n==1 and k not in pins and k not in links:errors.append(['dangling',str(k)])
        if n>=3 and k not in junctions:errors.append(['missing_junction',str(k)])
    for k in junctions:
        if degree[k]<3:errors.append(['invalid_junction',str(k)])
    for s in spec.sheets:
        ids=[e.id for e in s.entities if e.id in edges]
        lines=[sh.LineString(bodies[i].points) for i in ids]
        tree=sh.STRtree(lines)
        for i,g in enumerate(lines):
            check(len(errors)<5000,'too many wire errors')
            for j in tree.query(g,predicate='intersects'):
                if j<=i:continue
                h=lines[j]
                if g.intersection(h).length>0:errors.append(['overlap',ids[i],ids[j]])
                elif not set(edges[ids[i]])&set(edges[ids[j]]):errors.append(['unsplit_contact',ids[i],ids[j]])
    nets={t:n.name for n in spec.nets for t in n.terminals}
    groups=defaultdict(list)
    for p,t in pins.items():groups[root(p)].append(t)
    for n in spec.nets:
        if sum(n.terminals[0] in ts or bool(set(n.terminals)&set(ts)) for ts in groups.values())!=1:errors.append(['open',n.name])
    for ts in groups.values():
        if len({nets[t] for t in ts})>1:errors.append(['short',*sorted(ts)])
    wires=[]
    for i,(a,b) in sorted(edges.items()):
        ts=groups.get(root(a),[])
        if not ts:errors.append(['floating',i])
        wires.append(dict(id=i,page=a[0],number=f'W{len(wires)+1:04}',nets=sorted({nets[t] for t in ts})))
    return dict(status='FAIL' if errors else 'PASS',errors=errors[:100],error_count=len(errors),wires=wires,components=list(groups.values()))
