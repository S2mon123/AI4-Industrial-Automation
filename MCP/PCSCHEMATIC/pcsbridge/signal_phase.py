"""Strict stored phase guard plus fresh native identity/list reads.

Heavy symbol metadata is inherited from the exact, hash-bound active capture;
only native identities and returned relationship rows are new in this phase.
"""
import copy,json
from collections import Counter
from .offline import decode,TOKEN
from .native import items,invoke_out
from .errors import BridgeError

def phase_records(raw,selected):
    page=None;rows=[];in_signal=False
    for line in decode(raw).splitlines():
        if not line.startswith('.'):continue
        f=[m.group()[1:-1] if m.group()[:1] in ('\"',"'") else m.group() for m in TOKEN.finditer(line)]
        tag=f[0]
        if tag=='.PCsCADProject':
            for n in (1,5,6):f[n]='NATIVE_SAVE_METADATA'
        elif tag=='.PCsCADSymbol':
            page=None
            for n in (2,3,4,5):f[n]='NATIVE_DERIVED_LIBRARY_BOUNDS'
        elif tag=='.PageNo':page=f[1]
        if tag=='.com':
            in_signal=(page,int(float(f[3])),int(float(f[4]))) in selected
            if in_signal:
                if f[9] not in ('10','14'):raise BridgeError('MEASUREMENT_PHASE_CHANGED_DESIGN','Signal phase type is outside the declared conversion.')
                f[9]='DECLARED_REMOVED_SIGNAL_ROLE'
        elif in_signal and tag in ('.SymbRef','.SignalRef'):continue
        elif in_signal and tag=='.con':f[1]=str(int(f[1])&~1)
        if tag=='.con' and len(f)>6:f[6]='NATIVE_CONNECTION_INDEX'
        if tag=='.LayTab':f[3]=str(int(f[3])&~128)
        if tag=='.SignalRef' and len(f)>11:f[11]=str(int(f[11])&~16)
        if tag=='.end':in_signal=False
        rows.append(json.dumps(f,ensure_ascii=False,separators=(',',':')))
    return Counter(rows)

def capture_phase(adapter,path,active,selected):
    import pythoncom
    by_pose={(p['number'],s['name'],tuple(s['position_mm'])):s for p in active['pages'] for s in p['symbols']};doc=adapter._open(path);pages=[];cache={};identity_map={}
    try:
        for pi,p in enumerate(items(doc.Drawing.Pages,250)):
            number=str(p.PageNumber);symbols=[]
            for s in items(p.Symbols,5000):
                handle=int(s.Handle);name=str(s.FullName);pos=tuple(v/1000 for v in invoke_out(s,'GetPosition',[pythoncom.VT_I4]*3));key=(number,name,pos);old=by_pose.get(key)
                if old is None:raise BridgeError('MEASUREMENT_PHASE_CHANGED_DESIGN','Phase native symbol identity is not in the active capture.')
                row=copy.deepcopy(old);row['handle']=handle
                if key in selected:
                    if int(s.SymbolType1)!=14 or bool(s.WithReference):raise BridgeError('MEASUREMENT_PHASE_CHANGED_DESIGN','The saved/reopened signal role was not removed.')
                    row['symbol_type']=14;row['with_reference']=False;row['reference_text_layout']=None
                symbols.append(row);cache[handle]=row;identity_map[handle]=old['handle']
            if len(symbols)!=len(active['pages'][pi]['symbols']):raise BridgeError('MEASUREMENT_PHASE_CHANGED_DESIGN','Phase native object set differs from the active capture.')
            pages.append({**active['pages'][pi],'symbols':symbols})
        if len(pages)!=len(active['pages']):raise BridgeError('MEASUREMENT_PHASE_CHANGED_DESIGN','Phase page set changed.')
        lists=adapter._lists_document(doc,path,cache)['lists']
        return {'pages':pages,'native_lists':lists,'capture_scope':'single-open-document','capture_profile':'native-reopened-identities-and-list-rows-with-stored-record-guard','metadata_inherited_from_active_capture':True,'new_native_reads':'Every symbol handle, name and position, selected signal type/reference flag, and all generated list relationships. Other attributes/line geometry come from the hash-bound active capture and are independently protected by exact stored phase comparison.'}
    finally:doc.Close(False,'')
