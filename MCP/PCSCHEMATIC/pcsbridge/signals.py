"""Explicit signal portal occurrences; electrical proof still comes from native lists."""
def portals(plan):
    pages={s['id']:p['id'] for p in plan['pages'] for s in p.get('symbols',[])}
    return [{'page':pages[c[side]['symbol_id']],'position_mm':c['via_reference'][side+'_mm'],
             'name':c['via_reference']['signal_name'],'connection':c['id'],'net_id':c['net_id'],'side':side,'name_text':c['via_reference'].get(side+'_name_text')}
            for c in plan.get('connections',[]) if c.get('via_reference') for side in ('from','to')]

def wire_count(plan,page_id):
    pages={s['id']:p['id'] for p in plan['pages'] for s in p.get('symbols',[])}
    return sum(int(pages[c['from']['symbol_id']]==page_id)+int(bool(c.get('via_reference')) and pages[c['to']['symbol_id']]==page_id) for c in plan.get('connections',[]))
