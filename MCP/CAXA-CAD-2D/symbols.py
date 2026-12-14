from core import check
def place(spec,sheet,placements,definitions):
    from core import DrawingSpec
    from engineering import review
    check(1<=len(placements)<=500,'placement count')
    data=spec.model_dump()
    data['blocks'].extend(d.model_dump() for d in definitions)
    s=next((s for s in data['sheets'] if s['id']==sheet),None)
    check(s,'unknown sheet')
    for p in placements:
        check(not(spec.layers.get(p.layer) and spec.layers[p.layer].locked),'locked destination')
        s['inserts'].append(p.model_dump())
    out=DrawingSpec(**data)
    return dict(spec=out.model_dump(exclude_defaults=True),plan=review(out))
