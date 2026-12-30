"""Exact non-electrical stroke union comparison, independent of electrical proof."""
import math
from collections import defaultdict

MODE='native-stroke-union-1'
def stroke_union(polylines):
    groups=defaultdict(list)
    for points in polylines:
        for a,b in zip(points,points[1:]):
            a=tuple(round(x*1000) for x in a[:2]);b=tuple(round(x*1000) for x in b[:2])
            dx,dy=b[0]-a[0],b[1]-a[1]
            divisor=math.gcd(abs(dx),abs(dy))
            if divisor==0:continue
            ux,uy=dx//divisor,dy//divisor
            if ux<0 or ux==0 and uy<0:ux,uy=-ux,-uy
            key=(ux,uy,ux*a[1]-uy*a[0]);ta=ux*a[0]+uy*a[1];tb=ux*b[0]+uy*b[1]
            groups[key].append(tuple(sorted((ta,tb))))
    result={}
    for key,intervals in groups.items():
        merged=[]
        for start,end in sorted(intervals):
            if merged and start<=merged[-1][1]:merged[-1]=(merged[-1][0],max(end,merged[-1][1]))
            else:merged.append((start,end))
        result[key]=tuple(merged)
    return result

def compare_strokes(spec,native):
    invalid_z=[line['handle'] if 'handle' in line else i for i,line in enumerate(native.get('lines',[])) if not line['electrical'] and any(len(p)>2 and p[2]!=0 for p in line['points_mm'])]
    expected=stroke_union([line['points_mm'] for line in spec.get('lines',[]) if not line.get('electrical',False)])
    actual=stroke_union([line['points_mm'] for line in native.get('lines',[]) if not line['electrical']])
    missing=[{'line':list(key),'expected_intervals':[list(x) for x in intervals],'actual_intervals':[list(x) for x in actual.get(key,())]} for key,intervals in expected.items() if actual.get(key)!=intervals]
    extra=[{'line':list(key),'actual_intervals':[list(x) for x in intervals]} for key,intervals in actual.items() if key not in expected]
    return {'status':'PASS' if not missing and not extra and not invalid_z else 'FAIL','mode':MODE,'missing_or_changed':missing,'extra':extra,'unexpected_nonzero_z':invalid_z,
            'expected_graphic_objects':sum(not x.get('electrical',False) for x in spec.get('lines',[])),
            'actual_graphic_objects':sum(not x['electrical'] for x in native.get('lines',[])),
            'scope':'Exact union of non-electrical straight strokes in integer micrometre coordinates. Allows native merge/split/overlap normalization only; never adds or proves an electrical connection.'}
