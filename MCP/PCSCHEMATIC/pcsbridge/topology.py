"""Compare declared ports with V17 relational evidence. Coordinates only bind identities."""
from collections import defaultdict

def relational_edges(snapshot):
    edges=set();evidence=[];issues=[]
    for kind,pairs in [('terminals',[(4,0),(5,9)]),('cables',[(5,0)])]:
        table=snapshot.get('native_lists',{}).get(kind,{})
        if table.get('status')!='PASS':issues.append({'code':'NATIVE_LIST_UNAVAILABLE','list':kind});continue
        for row_index,row in enumerate(table.get('rows',[])):
            data={x['datatype']:x for x in row}
            for first,second in pairs:
                a=data.get(first);b=data.get(second)
                if not a or not b or not a.get('symbol') or not b.get('symbol'):continue
                if a['pin_index']<0 or b['pin_index']<0:continue
                edge=tuple(sorted(((a['symbol']['handle'],a['pin_index']),(b['symbol']['handle'],b['pin_index']))))
                if edge[0]==edge[1]:continue
                edges.add(edge);evidence.append({'edge':[list(x) for x in edge],'list':kind,'row':row_index,'datatypes':[first,second]})
    return edges,evidence,issues

def compare_intent(plan,snapshot):
    from .signals import portals,wire_count
    occurrences=portals(plan)
    differences=[];binding={};native_to_stable={};expected=set();connection_names={};graphic_checks=[];device_groups=defaultdict(set)
    actual_pages={p['number']:p for p in snapshot.get('pages',[])}
    if snapshot.get('capture_scope')!='single-open-document':
        return {'status':'PARTIAL','native_connectivity_verified':False,'differences':[{'code':'CAPTURE_SCOPE_INSUFFICIENT'}]}
    expected_pages={p['number'] for p in plan['pages']}
    if expected_pages!=set(actual_pages) or len(actual_pages)!=len(snapshot.get('pages',[])):
        differences.append({'code':'PAGE_SET_MISMATCH'})
    for page in plan['pages']:
        native=actual_pages.get(page['number'])
        if not native:differences.append({'code':'PAGE_MISSING','page':page['id']});continue
        if native.get('title') is not None and native['title']!=page.get('title'):differences.append({'code':'PAGE_TITLE_MISMATCH','page':page['id']})
        for field in ('page_function','ref_des_location','ref_des_function'):
            if field in page and native.get(field)!=page[field]:differences.append({'code':'PAGE_ATTRIBUTE_MISMATCH','field':field,'page':page['id']})
        page_portals=[x for x in occurrences if x['page']==page['id']]
        if len(native.get('symbols',[]))!=len(page.get('symbols',[]))+len(page_portals):differences.append({'code':'SYMBOL_SET_COUNT_MISMATCH','page':page['id']})
        for portal in page_portals:
            matches=[s for s in native.get('symbols',[]) if s['name']==portal['name'] and s['position_mm'][:2]==[round(x*1000)/1000 for x in portal['position_mm']]]
            if len(matches)!=1 or matches[0].get('symbol_type')!=10 or not matches[0].get('with_reference'):
                differences.append({'code':'NATIVE_SIGNAL_PORTAL_MISMATCH','connection':portal['connection'],'side':portal['side']})
            elif portal.get('name_text'):
                from .text_layout import matches as layout_matches
                if not layout_matches(portal['name_text'],matches[0]['name_text_layout']):differences.append({'code':'NATIVE_SIGNAL_TEXT_LAYOUT_MISMATCH','connection':portal['connection'],'side':portal['side']})
        if page.get('graphics_verification')=='native-stroke-union-1':
            from .graphics import compare_strokes
            check=compare_strokes(page,native)
            graphic_checks.append({'page':page['id'],**check})
            if check['status']!='PASS':differences.append({'code':'GRAPHIC_STROKES_MISMATCH','page':page['id'],'comparison':check})
            if sum(x['electrical'] for x in native.get('lines',[]))!=wire_count(plan,page['id']):differences.append({'code':'ELECTRICAL_LINE_COUNT_MISMATCH','page':page['id']})
        elif 'line_count' in native and native['line_count']!=wire_count(plan,page['id'])+len(page.get('lines',[])):
            differences.append({'code':'LINE_SET_COUNT_MISMATCH','page':page['id']})
        for symbol in page.get('symbols',[]):
            matches=[s for s in native.get('symbols',[]) if s['name']==symbol['name'] and s['position_mm'][:2]==[round(symbol['x_mm']*1000)/1000,round(symbol['y_mm']*1000)/1000]]
            if len(matches)!=1:differences.append({'code':'SYMBOL_BINDING_AMBIGUOUS','symbol':symbol['id']});continue
            s=matches[0]
            if symbol.get('name_text'):
                from .text_layout import matches as layout_matches
                if not layout_matches(symbol['name_text'],s['name_text_layout']):differences.append({'code':'NATIVE_NAME_TEXT_LAYOUT_MISMATCH','symbol':symbol['id']})
            if plan.get('devices'):
                group=s.get('component_group')
                if type(group) is not int or group<=0:differences.append({'code':'NATIVE_DEVICE_GROUP_MISSING','symbol':symbol['id']})
                else:device_groups[symbol['device_id']].add(group)
            for field in ('type','article'):
                if field in symbol and s.get(field)!=symbol[field]:differences.append({'code':'COMPONENT_METADATA_MISMATCH','symbol':symbol['id'],'field':field})
            component=symbol.get('component_binding',{})
            if component.get('contact_semantics') and s.get('symbol_type')!=component['contact_semantics']['expected_symbol_type']:
                differences.append({'code':'CONTACT_SEMANTICS_MISMATCH','symbol':symbol['id']})
            if 'catalog_state' in component and s.get('state')!=component['catalog_state']:differences.append({'code':'CATALOG_STATE_MISMATCH','symbol':symbol['id']})
            if component.get('pin_metadata'):
                for index,metadata in zip(component['catalog_native_pin_order'],component['pin_metadata']):
                    pin=s['pins'][index] if index<len(s['pins']) else {}
                    if (pin.get('name'),pin.get('function'))!=(metadata['name'],metadata['function']):differences.append({'code':'PLC_PIN_METADATA_MISMATCH','symbol':symbol['id'],'index':index})
            if s['rotation']!=symbol.get('rotation',0):differences.append({'code':'ROTATION_MISMATCH','symbol':symbol['id']})
            for pin in symbol.get('pins',[]):
                if pin['index']>=len(s['pins']):differences.append({'code':'PIN_MISSING','symbol':symbol['id'],'pin':pin['id']});continue
                actual=s['pins'][pin['index']]
                if 'expected_name' in pin and actual['name']!=pin['expected_name']:differences.append({'code':'PIN_NAME_MISMATCH','symbol':symbol['id'],'pin':pin['id']})
                key=(symbol['id'],pin['id']);native_key=(s['handle'],pin['index'])
                binding[key]=native_key;native_to_stable[native_key]=key
    native_group_owners={}
    for device,groups in device_groups.items():
        if len(groups)!=1:differences.append({'code':'NATIVE_DEVICE_GROUP_SPLIT','device':device,'native_groups':sorted(groups)})
        for group in groups:
            if group in native_group_owners and native_group_owners[group]!=device:
                differences.append({'code':'NATIVE_DEVICE_GROUP_ALIAS','devices':[native_group_owners[group],device],'native_group':group})
            native_group_owners[group]=device
    for connection in plan.get('connections',[]):
        a=connection.get('from',{});b=connection.get('to',{})
        ka=(a.get('symbol_id'),a.get('pin_id'));kb=(b.get('symbol_id'),b.get('pin_id'))
        if ka not in binding or kb not in binding:differences.append({'code':'ENDPOINT_NOT_BOUND','connection':connection['id']});continue
        edge=tuple(sorted((binding[ka],binding[kb])));expected.add(edge);connection_names[edge]=connection['id']
    actual,evidence,issues=relational_edges(snapshot)
    if plan.get('verification_mode')=='native-net-paths-1':
        from .native_paths import compare_paths
        result=compare_paths(plan,snapshot,binding,expected,connection_names,differences,actual,evidence,issues)
        result['graphics_validation']=graphic_checks
        return result
    missing=expected-actual;unexpected=actual-expected
    for edge in missing:differences.append({'code':'NATIVE_EDGE_NOT_PROVEN','connection':connection_names[edge]})
    for edge in unexpected:differences.append({'code':'UNEXPECTED_NATIVE_EDGE','endpoints':[list(native_to_stable.get(x,('UNBOUND',str(x)))) for x in edge]})
    mismatch=any(d['code'] not in ('NATIVE_EDGE_NOT_PROVEN',) for d in differences)
    # Missing relations remain PARTIAL: line geometry or a count cannot prove a missing native edge.
    status='FAIL' if mismatch else 'PARTIAL' if missing or issues else 'PASS'
    return {'status':status,'native_connectivity_verified':status=='PASS','expected_edges':len(expected),'proven_native_edges':len(expected&actual),
            'differences':differences,'evidence':evidence,'coverage_issues':issues,'native_read_this_call':False,
            'scope':'exact declared pin-pair edges in native terminal/cable relations; no contact/coil internal shorting is inferred',
            'geometry_used_for':'stable object binding only, never as electrical proof'}

def relation_signature(snapshot):
    mapping={}
    for page in snapshot.get('pages',[]):
        for symbol in page.get('symbols',[]):
            for pin in symbol['pins']:
                mapping[(symbol['handle'],pin['index'])]=(page['page'],*symbol['position_mm'][:2],symbol['symbol_type'],pin['index'])
    edges,_,issues=relational_edges(snapshot);result=set()
    for a,b in edges:
        if a not in mapping or b not in mapping:issues.append({'code':'RELATION_ENDPOINT_UNBOUND'});continue
        result.add(tuple(sorted((mapping[a],mapping[b]))))
    return result,issues

def edited_intent(plan,edits):
    import copy
    result=copy.deepcopy(plan)
    for edit in edits:
        page=result['pages'][edit['page']-1]
        if 'page_title' in edit:page['title']=edit['page_title']
        if 'symbol' not in edit:continue
        matches=[s for s in page.get('symbols',[]) if s['name']==edit['symbol']]
        if len(matches)!=1:
            if set(edit)<= {'page','symbol','name_text','reference_text'} and ('name_text' in edit or 'reference_text' in edit):
                from .signals import portals
                matching=[p for p in portals(result) if p['page']==page['id'] and p['name']==edit['symbol']]
                if len(matching)==1:continue # Display-only edit to an explicitly declared generated signal; electrical intent is unchanged.
            raise ValueError('Edit cannot be mapped to one stable intent symbol or declared display-only signal portal.')
        symbol=matches[0]
        if 'name' in edit:
            symbol['name']=edit['name']
            for device in result.get('devices',[]):
                if device['id']==symbol['device_id']:device['tag']=edit['name']
        for field in ('x_mm','y_mm','rotation'):
            if field in edit:symbol[field]=edit[field]
    return result
