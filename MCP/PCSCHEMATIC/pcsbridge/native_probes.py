"""Fixed, bounded vendor API experiments; no supplied code or unowned documents."""
import json
from pathlib import Path

def fanout_probe(adapter,folder):
    import pythoncom
    from .native import invoke_out
    from .topology import relational_edges
    adapter.connect();adapter.cfg.writable();target=folder/'fanout-probe.pro';doc=adapter._new('',target)
    try:
        terminal=adapter._load_library(doc,adapter.cfg.executable.parent/'SYMBOL/MISC/P_TERM.SYM')
        signal=adapter._load_library(doc,adapter.cfg.executable.parent/'SYMBOL/MISC/SGSIGNAL.SYM')
        for i,(tag,net,y,sy,index) in enumerate([
          ('-X_SOURCE','EA_SHARED',150000,90000,3),('-X_TARGET_A','EA_SHARED',50000,150000,4),
          ('-X_TARGET_B','EA_SHARED',50000,150000,4),('-X_ISOLATED','EA_OTHER',50000,150000,4)]):
            page=doc.Drawing.Pages.Item(0) if i==0 else doc.Drawing.Pages.Add(0,'')
            page.PageNumber=str(i+1);page.Title='Shared signal fanout probe '+str(i+1)
            t=page.Symbols.Add(terminal);t.SetPosition(100000,y,0);t.SymbolTexts.NameText.Value=tag
            s=page.Symbols.Add(signal);s.SetPosition(100000,sy,0);s.SymbolTexts.NameText.Value=net;s.WithReference=True
            line=page.Lines.Add();line.IsElectrical=True
            for port in (t.Connections.Item(index),s.Connections.Item(0)):line.AddPointXYZ(*invoke_out(port,'GetPosition',[pythoncom.VT_I4]*3))
            page.JoinConnectionsToCrossingLines();page.CreateJoins()
        doc.SaveAs(str(target))
    finally:doc.Close(False,'')
    snapshot=adapter.capture(target);mapping={s['handle']:s['name'] for p in snapshot['pages'] for s in p['symbols']}
    edges,evidence,issues=relational_edges(snapshot)
    observed={tuple(sorted(((mapping.get(a,'UNBOUND'),ai),(mapping.get(b,'UNBOUND'),bi)))) for ((a,ai),(b,bi)) in edges}
    expected={tuple(sorted((('-X_SOURCE',3),('-X_TARGET_A',4)))),tuple(sorted((('-X_SOURCE',3),('-X_TARGET_B',4))))}
    report={'status':'PASS' if observed==expected and not issues else 'PARTIAL','source_to_both_targets_proven':expected<=observed,
            'native_relationships':[[list(x) for x in e] for e in sorted(observed)],'native_evidence':evidence,'coverage_issues':issues,
            'scope':'Shared native signal name, one source and two destination terminals on separate pages, fourth isolated negative control; saved/reopened native list relations only.'}
    (folder/'native-snapshot.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),'utf8')
    (folder/'fanout-results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
    return {'file':str(target),'report':report,'status':report['status']}

def signal_probe(adapter,folder):
    import pythoncom
    from .native import items,invoke_out
    from .topology import relational_edges
    adapter.connect();adapter.cfg.writable()
    target=folder/'signal-probe.pro'
    doc=adapter._new('',target)
    try:
        terminal=adapter._load_library(doc,adapter.cfg.executable.parent/'SYMBOL/MISC/P_TERM.SYM')
        signal=adapter._load_library(doc,adapter.cfg.executable.parent/'SYMBOL/MISC/SGSIGNAL.SYM')
        declared=[]
        for i,(tag,net,terminal_y,signal_y,pin) in enumerate([
            ('-X_SIGNAL_SOURCE','TEST_SLIDE_NET',150000,90000,3),
            ('-X_SIGNAL_TARGET','TEST_SLIDE_NET',50000,150000,4),
            ('-X_SIGNAL_ISOLATED','DIFFERENT_NET',50000,150000,4)]):
            page=doc.Drawing.Pages.Item(0) if i==0 else doc.Drawing.Pages.Add(0,'')
            page.PageNumber=str(i+1);page.Title='Native signal relationship probe '+str(i+1)
            t=page.Symbols.Add(terminal);t.SetPosition(100000,terminal_y,0);t.SymbolTexts.NameText.Value=tag
            s=page.Symbols.Add(signal);s.SetPosition(100000,signal_y,0);s.SymbolTexts.NameText.Value=net;s.WithReference=True
            wire=page.Lines.Add();wire.IsElectrical=True
            a=t.Connections.Item(pin);b=s.Connections.Item(0)
            for endpoint in (a,b):wire.AddPointXYZ(*invoke_out(endpoint,'GetPosition',[pythoncom.VT_I4]*3))
            page.JoinConnectionsToCrossingLines();page.CreateJoins()
            declared.append({'terminal':tag,'terminal_pin':pin,'signal':net,'native_signal_type':int(s.SymbolType1),'native_signal_pins':int(s.Connections.Count)})
        doc.SaveAs(str(target))
    finally:doc.Close(False,'')
    snapshot=adapter.capture(target)
    mapping={s['handle']:s['name'] for p in snapshot['pages'] for s in p['symbols']}
    edges,evidence,issues=relational_edges(snapshot)
    relationships=[sorted([[mapping.get(h,'UNBOUND'),pin] for h,pin in edge]) for edge in sorted(edges)]
    expected=sorted([['-X_SIGNAL_SOURCE',3],['-X_SIGNAL_TARGET',4]])
    linked=expected in relationships
    isolated=any(any(name=='-X_SIGNAL_ISOLATED' for name,pin in relation) and any(name in ('-X_SIGNAL_SOURCE','-X_SIGNAL_TARGET') for name,pin in relation) for relation in relationships)
    report={'status':'PASS' if linked and not isolated and not issues else 'PARTIAL','declared':declared,
            'cross_page_terminal_relationship_proven':linked,'unrelated_net_remains_separate':not isolated,
            'relationships':relationships,'coverage_issues':issues,'native_evidence':evidence,
            'scope':'Actual native terminal relations after save/close/reopen; no name or coordinate inference.'}
    (folder/'native-snapshot.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),'utf8')
    (folder/'signal-results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
    return {'file':str(target),'report':report,'status':report['status']}

def routing_probe(adapter,folder):
    import pythoncom
    from .native import invoke_out
    from .topology import relational_edges
    adapter.connect();adapter.cfg.writable();target=folder/'routing-probe.pro';doc=adapter._new('',target)
    try:
        lib=adapter._load_library(doc,adapter.cfg.executable.parent/'SYMBOL/MISC/P_TERM.SYM')
        p=doc.Drawing.Pages.Item(0);p.PageNumber='1';p.Title='Native unjoined crossing test'
        placed={}
        for name,x,y in [('A',50,220),('B',250,50),('C',250,220),('D',50,50)]:
            s=p.Symbols.Add(lib);s.SetPosition(x*1000,y*1000,0);s.SymbolTexts.NameText.Value='-X_'+name;placed[name]=s
        for a,b in [('A','B'),('C','D')]:
            line=p.Lines.Add();line.IsElectrical=True
            for s,index in [(placed[a],3),(placed[b],4)]:line.AddPointXYZ(*invoke_out(s.Connections.Item(index),'GetPosition',[pythoncom.VT_I4]*3))
        p.JoinConnectionsToCrossingLines();p.CreateJoins()
        p=doc.Drawing.Pages.Add(0,'');p.PageNumber='2';p.Title='Native rotation convention'
        for i,rotation in enumerate((900,2700)):
            s=p.Symbols.Add(lib);s.SetPosition((100+i*100)*1000,150000,0);s.Rotation=rotation;s.SymbolTexts.NameText.Value='-ROT_'+str(rotation)
        doc.SaveAs(str(target))
    finally:doc.Close(False,'')
    snapshot=adapter.capture(target);edges,evidence,issues=relational_edges(snapshot)
    mapping={s['handle']:s['name'] for p in snapshot['pages'] for s in p['symbols']}
    observed={tuple(sorted(((mapping[a],ai),(mapping[b],bi)))) for ((a,ai),(b,bi)) in edges}
    expected={tuple(sorted((('-X_A',3),('-X_B',4)))),tuple(sorted((('-X_C',3),('-X_D',4))))}
    report={'status':'PASS' if observed==expected and not issues else 'PARTIAL','crossing_without_join_proven':observed==expected,
            'actual_edges':[[list(x) for x in edge] for edge in sorted(observed)],'native_evidence':evidence,'coverage_issues':issues,
            'rotations':[{'name':s['name'],'position_mm':s['position_mm'],'rotation':s['rotation'],'pins':s['pins']} for s in snapshot['pages'][1]['symbols']]}
    (folder/'native-snapshot.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),'utf8')
    (folder/'routing-results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
    return {'file':str(target),'report':report,'status':report['status']}
