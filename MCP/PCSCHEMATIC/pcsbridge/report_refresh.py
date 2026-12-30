"""Documented UpdateLists probe/refresh on an immutable-source native copy."""
import hashlib,json
from pathlib import Path
from .errors import BridgeError
from .native import items,invoke_out
from .capability_plans import exact,text

KINDS={'parts':4,'components':6,'terminals':7,'plc':9,'index':3,'cables':8}

def prepare(spec,cfg):
    exact(spec,('schema','source','source_sha256','reports'))
    if spec['schema']!='pcs-native-report-refresh-1':raise BridgeError('INVALID_PLAN','Expected pcs-native-report-refresh-1.')
    source=cfg.path(spec['source'])
    if source.suffix.lower()!='.pro' or source.stat().st_size>24_000_000 or hashlib.sha256(source.read_bytes()).hexdigest()!=spec['source_sha256']:raise BridgeError('STALE_SOURCE','Report source must be a hash-bound PRO up to 24 MB.')
    reports=spec['reports']
    if not isinstance(reports,list) or not 1<=len(reports)<=6:raise BridgeError('INVALID_PLAN','Select 1-6 report kinds.')
    from .v17_assets import choose
    sources={'project':(source,spec['source_sha256'])};seen=set();prepared=[]
    for row in reports:
        exact(row,('kind','header','sha256','required_values'),('expected_quantities',))
        if row['kind'] not in KINDS or row['kind'] in seen:raise BridgeError('INVALID_PLAN','Report kinds must be unique and supported.')
        seen.add(row['kind'])
        if not isinstance(row['required_values'],list) or not 1<=len(row['required_values'])<=100 or not all(text(v) for v in row['required_values']):raise BridgeError('INVALID_PLAN','Each report needs explicit bounded expected values, not only a nonempty-page assertion.')
        if 'expected_quantities' in row and (row['kind']!='parts' or not isinstance(row['expected_quantities'],dict) or not row['expected_quantities'] or any(not text(k) or not text(v) for k,v in row['expected_quantities'].items())):raise BridgeError('INVALID_PLAN','Expected native design quantities must map exact article text to exact displayed quantity text for a parts report.')
        path,asset,_=choose(cfg,'page_headers',row['header'],row['sha256'])
        sources[row['kind']]=(path,row['sha256']);prepared.append(dict(row,page_function=KINDS[row['kind']],asset=asset))
    return prepared,sources

def page_values(page):
    rows=[]
    for owner,collection in [('page',page.Datafields),('header',page.PageHeader.Datafields if page.PageHeader is not None else None)]:
        if collection is None:continue
        for field in items(collection,10000):
            rows.append({'page':str(page.PageNumber),'owner':owner,'data_no':int(field.DataNo),'field':str(field.FieldName),'display':str(field.DisplayText),'pretext':str(field.Pretext),'position_mm':[v/1000 for v in invoke_out(field,'GetPosition',[3]*3)]})
    return rows

def bom_rows(values):
    """Read native report columns 62/63/69 on the same row; not buy quantities."""
    from collections import defaultdict
    grouped=defaultdict(list);rows=[]
    for field in values:
        if field['data_no'] in (62,63,69):grouped[(field.get('page',''),field['owner'])].append(field)
    for (page,owner),fields in grouped.items():
        columns={no:sorted({round(f['position_mm'][0],3) for f in fields if f['data_no']==no}) for no in (62,63,69)}
        # Factory multi-column layouts repeat each field column. Associate by
        # native page, row and equal left-to-right field-column rank. Never merge
        # same-height rows across pages or parallel table blocks.
        for column,x in enumerate(columns[63]):
            ys=sorted({round(f['position_mm'][1],3) for f in fields if f['data_no']==63 and round(f['position_mm'][0],3)==x},reverse=True)
            for y in ys:
                values_by_no={}
                for no in (62,63,69):
                    if len(columns[no])!=len(columns[63]):values_by_no[no]=set();continue
                    cx=columns[no][column];values_by_no[no]={f['display'] for f in fields if f['data_no']==no and round(f['position_mm'][0],3)==cx and round(f['position_mm'][1],3)==y and f['display']}
                articles=values_by_no[63];types=values_by_no[62];quantities=values_by_no[69]
                if not articles:continue
                rows.append({'page':page,'owner':owner,'native_table_column':column,'native_row_y_mm':y,'article':next(iter(articles)) if len(articles)==1 else None,'type':next(iter(types)) if len(types)==1 else None,'native_design_quantity':next(iter(quantities)) if len(quantities)==1 else None,'procurement_quantity':None,'status':'PASS' if len(articles)==1 and len(quantities)==1 and len(types)<=1 else 'PARTIAL','source_data_numbers':{'type':62,'article':63,'native_design_quantity':69},'extraction_scope':'Exact native filled fields, page/row/parallel table column; unresolved blank-article rows remain in the raw report values.'})
    return rows

def original_pages_signature(snapshot,count):
    from .measurements import strip_identity
    rows=[]
    for page in snapshot['pages'][:count]:
        row=strip_identity(page)
        # A real report refresh may update generated reference display values.
        # Electrical endpoint identities, groups, pins, geometry and user text remain exact.
        for symbol in row.get('symbols',[]):symbol.pop('reference_text_layout',None)
        rows.append(row)
    return rows

def filled_status(required,changed,reused,quantity_checks):
    return 'PASS' if all(required.values()) and (changed or reused) and all(quantity_checks.values()) else 'PARTIAL'

def registration_diagnostic(iid,selected):
    import winreg
    rows=[]
    for view in (winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY):
        row={'view':32 if view==winreg.KEY_WOW64_32KEY else 64,'selected_version':selected}
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,'Interface\\'+str(iid)+'\\TypeLib',0,winreg.KEY_READ|view) as key:
                tlbid=winreg.QueryValue(key,None);version=winreg.QueryValueEx(key,'Version')[0];row['interface_registered_version']=version
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,'TypeLib\\'+tlbid+'\\'+version+'\\0\\win32',0,winreg.KEY_READ|view) as key:
                path=winreg.QueryValue(key,None);row.update(registered_typelib=path,registered_path_exists=Path(path).is_file())
            row['version_mismatch']=version!=selected
        except OSError as e:row['winerror']=e.winerror
        rows.append(row)
    return rows

def update_dispatch(adapter,listing):
    """The actual V17 TLB puts UpdateLists on IPCsLists2, not IPCsLists.

    Query only this locally declared supported dual interface. Do not register
    a TLB, patch binaries, guess a DISPID or fall back to a menu command.
    """
    import pythoncom
    attempts=[]
    try:return listing._oleobj_,listing._oleobj_.GetIDsOfNames('UpdateLists'),[{'interface':'default IPCsLists','status':'PASS'}]
    except pythoncom.com_error as e:attempts.append({'interface':'default IPCsLists','hresult':e.hresult,'lookup':'UpdateLists'})
    lib=pythoncom.LoadTypeLib(str(adapter.cfg.executable.with_suffix('.tlb')))
    matches=[lib.GetTypeInfo(i) for i in range(lib.GetTypeInfoCount()) if lib.GetDocumentation(i)[0]=='IPCsLists2']
    if len(matches)!=1:raise BridgeError('CAPABILITY_BLOCKED','Selected V17 TLB has no unique IPCsLists2 declaration.',details={'attempts':attempts})
    iid=matches[0].GetTypeAttr()[0]
    phase='QueryInterface'
    try:
        dispatch=listing._oleobj_.QueryInterface(iid,pythoncom.IID_IDispatch)
        phase='GetIDsOfNames';dispid=dispatch.GetIDsOfNames('UpdateLists')
    except pythoncom.com_error as e:
        attempts.append({'interface':'IPCsLists2','iid':str(iid),'hresult':e.hresult,'phase':phase})
        attr=lib.GetLibAttr();version=str(attr[3])+'.'+str(attr[4])
        raise BridgeError('CAPABILITY_BLOCKED','Documented V17 IPCsLists2.UpdateLists could not be bound. Inspect actual registration evidence; no registry changes or UI fallback are performed.',details={'attempts':attempts,'registration':registration_diagnostic(iid,version)}) from e
    attempts.append({'interface':'IPCsLists2','iid':str(iid),'dispid':dispid,'status':'PASS'})
    return dispatch,dispid,attempts

def refresh(adapter,source,reports,files,target):
    adapter.connect();adapter.cfg.writable()
    if target.exists():raise BridgeError('EXISTS','Report output exists.')
    doc=adapter._open(source);source_hash=hashlib.sha256(source.read_bytes()).hexdigest();before=None;calls=[]
    try:
        # Official reference documents this method, but V17 dispatch must prove it.
        try:dispatch,dispid,binding=update_dispatch(adapter,doc.Drawing.Lists)
        except BridgeError as e:
            if e.code!='CAPABILITY_BLOCKED':raise
            dispatch=None;binding=[{'route':'original-native-V17-module','direct_binding_diagnostic':e.as_dict()}]
        before=adapter._inventory(doc,source,True);count=int(doc.Drawing.Pages.Count);existing_pages=items(doc.Drawing.Pages,250);groups=[];reused=[]
        numbers={str(p.PageNumber) for p in existing_pages};next_number=count+1
        for report in reports:
            matches=[p for p in existing_pages if int(p.PageFunction)==report['page_function']]
            if matches:
                if any(p.PageHeader is None for p in matches):raise BridgeError('CAPABILITY_BLOCKED','Existing report pages have no native header; refusing to replace them implicitly.')
                groups.append(matches);reused.append(True);continue
            if int(doc.Drawing.Pages.Count)>=250:raise BridgeError('RESOURCE_LIMIT','Native report page limit would be exceeded.')
            while str(next_number) in numbers:next_number+=1
            page=doc.Drawing.Pages.Add(0,'');page.PageNumber=str(next_number);numbers.add(str(next_number));next_number+=1
            page.Title='Native '+report['kind'];page.PageFunction=report['page_function']
            from .header_fields import ensure
            ensure(doc.Drawing,Path(files[report['kind']]))
            if not page.LoadPageHeader(files[report['kind']]):raise BridgeError('NATIVE_HEADER_FAILED','Report header did not load.')
            groups.append([page]);reused.append(False)
        empty=[[v for p in group for v in page_values(p)] for group in groups]
        if dispatch is None:
            from .native_report_module import update
            module=update(adapter,doc,[report['page_function'] for report in reports],target.parent)
            binding.append({'route':'original-native-V17-module','module_sha256':module['module_sha256'],'native_receipt':module['receipt']})
            calls=[{'kind':report['kind'],'function':report['page_function'],'returned':True,'route':'native-module'} for report in reports]
        else:
            for report in reports:
                dispatch.InvokeTypes(dispid,0,1,(24,0),((3,1),),report['page_function'])
                calls.append({'kind':report['kind'],'function':report['page_function'],'returned':True,'route':'direct-COM'})
        doc.SaveAs(str(target))
    finally:doc.Close(False,'')
    doc=adapter._open(target)
    try:
        snapshot=adapter._inventory(doc,target,True);actual=[]
        for report,blank,reused_existing in zip(reports,empty,reused):
            pages=[p for p in items(doc.Drawing.Pages,250) if int(p.PageFunction)==report['page_function']]
            values=[v for p in pages for v in page_values(p)];display=[v['display'] for v in values]
            filled=[v['display'][len(v['pretext']):] if v['display'].startswith(v['pretext']) else v['display'] for v in values]
            required={s:any(s in v for v in filled) for s in report['required_values']}
            changed=values!=blank
            rows=bom_rows(values) if report['kind']=='parts' else []
            expected=report.get('expected_quantities',{});quantity_checks={article:len([r for r in rows if r['article']==article])==1 and next((r['native_design_quantity'] for r in rows if r['article']==article),None)==qty for article,qty in expected.items()}
            actual.append({'kind':report['kind'],'pages':len(pages),'values':values,'required_values_found':required,'filled_content_changed':changed,'reused_existing_native_headers':reused_existing,'native_bom_rows':rows,'expected_design_quantities_found':quantity_checks,'procurement_quantities_verified':False,'status':filled_status(required,changed,reused_existing,quantity_checks)})
    finally:doc.Close(False,'')
    from .source_pages import preserved as preservation
    guard=preservation(before,snapshot);preserved=guard['original_pages_preserved']
    result={'status':'FAIL' if not preserved else 'PASS' if all(r['status']=='PASS' for r in actual) else 'PARTIAL','file':str(target),'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'source_snapshot_unchanged':hashlib.sha256(source.read_bytes()).hexdigest()==source_hash,'original_page_properties_preserved':preserved,'source_preservation':guard,'pages_before':count,'pages_after':len(snapshot['pages']),'native_refresh_calls':calls,'interface_binding':binding,'reports':actual,'reopened':True,'scope':'Actual V17 UpdateLists with native report headers and explicit readback values. Missing report kinds create selected headers; existing native report headers are reused, not duplicated or replaced. Empty headers/transport cannot pass. Full electrical topology/procurement acceptance is separate.'}
    (target.parent/'native-report-refresh.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
    return result
