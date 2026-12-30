"""Conservative preflight for native wire routes in exact integer CAD coordinates."""
def on_segment(point,a,b):
    x,y=point[:2];ax,ay=a[:2];bx,by=b[:2]
    return (x-ax)*(by-ay)==(y-ay)*(bx-ax) and min(ax,bx)<=x<=max(ax,bx) and min(ay,by)<=y<=max(ay,by)

def intersects(a,b,c,d):
    def orientation(p,q,r):return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    v1,v2,v3,v4=orientation(a,b,c),orientation(a,b,d),orientation(c,d,a),orientation(c,d,b)
    if ((v1>0 and v2<0) or (v1<0 and v2>0)) and ((v3>0 and v4<0) or (v3<0 and v4>0)):return True
    return any((v==0 and on_segment(p,x,y)) for v,p,x,y in ((v1,c,a,b),(v2,d,a,b),(v3,a,c,d),(v4,b,c,d)))

def validate_routes(routes,pins,crossovers=()):
    declared={frozenset((x['connection_a'],x['connection_b'])) for x in crossovers if x.get('connected') is False}
    def proper(a,b,c,d):
        def orient(p,q,r):return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
        return orient(a,b,c)*orient(a,b,d)<0 and orient(c,d,a)*orient(c,d,b)<0
    issues=[]
    for route in routes:
        for a,b in zip(route['points'],route['points'][1:]):
            if a==b:issues.append({'code':'ZERO_LENGTH_ROUTE_SEGMENT','connection':route['id']})
            for key,point in pins.items():
                if key not in route['endpoints'] and on_segment(point,a,b):issues.append({'code':'UNDECLARED_PIN_INTERSECTION','connection':route['id'],'pin':list(key)})
    for i,route in enumerate(routes):
        for other in routes[i+1:]:
            if route['page']!=other['page']:continue
            common=set(route['endpoints'])&set(other['endpoints'])
            for a,b in zip(route['points'],route['points'][1:]):
                for c,d in zip(other['points'],other['points'][1:]):
                    if not intersects(a,b,c,d):continue
                    pair=frozenset((route.get('connection_id',route['id']),other.get('connection_id',other['id'])))
                    if pair in declared and proper(a,b,c,d):continue
                    allowed=False
                    for key in common:
                        point=pins[key]
                        if point in (a,b) and point in (c,d):
                            # Permit only a single shared declared port, not overlapping trunks.
                            overlap={tuple(p) for p in (a,b,c,d) if on_segment(p,a,b) and on_segment(p,c,d)}
                            allowed=len(overlap)==1
                    if not allowed:issues.append({'code':'NATIVE_JUNCTION_OR_CROSSOVER_REQUIRED','connections':[route['id'],other['id']]})
    return issues
