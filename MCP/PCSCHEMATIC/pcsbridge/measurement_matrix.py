"""Fixed V17 wire/signal/fanout/crossover controls for native measurements."""
import json

def probe(adapter,folder):
    import pythoncom
    from .native import invoke_out
    from .measurements import instrument,native_paths
    adapter.connect();adapter.cfg.writable();source=folder/'matrix-source.pro';target=folder/'matrix-measurement.pro';doc=adapter._new('',source)
    checks=[]
    try:
        switch=adapter._load_library(doc,adapter.cfg.executable.parent/'SYMBOL/EN60617/07-02-01.SYM');signal=adapter._load_library(doc,adapter.cfg.executable.parent/'SYMBOL/MISC/SGSIGNAL.SYM')
        def page(n,title):
            p=doc.Drawing.Pages.Item(0) if n==1 else doc.Drawing.Pages.Add(0,'');p.PageNumber=str(n);p.Title=title;return p
        def symbol(p,name,x,y,rotation=0):
            s=p.Symbols.Add(switch);s.SetPosition(round(x*1000),round(y*1000),0);s.Rotation=rotation;s.SymbolTexts.NameText.Value=name;return s
        def pin(s,index):return [x/1000 for x in invoke_out(s.Connections.Item(index),'GetPosition',[pythoncom.VT_I4]*3)]
        def wire(p,points):
            l=p.Lines.Add();l.IsElectrical=True
            for x,y,*_ in points:l.AddPointXYZ(round(x*1000),round(y*1000),0)
        def finalize(p):doc.ActivePage=p;p.JoinConnectionsToCrossingLines();p.JoinParkedLines();p.CreateJoins()
        def check(id,a,ai,b,bi,expected):checks.append({'id':id,'from':[a,ai],'to':[b,bi],'expected':expected})
        p=page(1,'V17 direct wires and isolated nets');syms={}
        for name,x,y in [('-A1',100,240),('-A2',100,170),('-B1',260,240),('-B2',260,170)]:syms[name]=symbol(p,name,x,y)
        for a,b in [('-A1','-A2'),('-B1','-B2')]:wire(p,[pin(syms[a],1),pin(syms[b],0)])
        finalize(p);check('direct-A','-A1',1,'-A2',0,True);check('direct-B','-B1',1,'-B2',0,True);check('isolated-net','-A1',1,'-B2',0,False);check('no-contact-short','-A1',0,'-A2',0,False)
        for n,name,net,y in [(2,'-S_SOURCE','EA_V17_SHARED',220),(3,'-S_TARGET1','EA_V17_SHARED',80),(4,'-S_TARGET2','EA_V17_SHARED',80),(5,'-S_ISOLATED','EA_V17_OTHER',80)]:
            p=page(n,'V17 cross-page signal and fanout '+str(n));s=symbol(p,name,120,y);sg=p.Symbols.Add(signal);sg.SetPosition(120000,150000,0);sg.SymbolTexts.NameText.Value=net;sg.WithReference=True
            wire(p,[pin(s,1 if n==2 else 0),pin(sg,0)]);finalize(p)
        check('cross-page-1','-S_SOURCE',1,'-S_TARGET1',0,True);check('cross-page-fanout','-S_SOURCE',1,'-S_TARGET2',0,True);check('different-signal-negative','-S_SOURCE',1,'-S_ISOLATED',0,False)
        p=page(6,'V17 unjoined orthogonal crossing');a=symbol(p,'-CROSS_A1',150,240);b=symbol(p,'-CROSS_A2',150,50);c=symbol(p,'-CROSS_B1',50,130,900);d=symbol(p,'-CROSS_B2',280,130,900)
        wire(p,[pin(a,1),pin(b,0)]);wire(p,[pin(c,1),pin(d,0)]);finalize(p)
        check('crossing-vertical','-CROSS_A1',1,'-CROSS_A2',0,True);check('crossing-horizontal','-CROSS_B1',1,'-CROSS_B2',0,True);check('crossing-not-joined','-CROSS_A1',1,'-CROSS_B2',0,False)
        p=page(7,'V17 intended T junction');a=symbol(p,'-T_SOURCE',50,220);b=symbol(p,'-T_TARGET1',150,80);c=symbol(p,'-T_TARGET2',250,80)
        wire(p,[pin(a,1),[50,150,0],[150,150,0],[250,150,0],pin(c,0)]);wire(p,[[150,150,0],pin(b,0)]);finalize(p)
        check('junction-branch1','-T_SOURCE',1,'-T_TARGET1',0,True);check('junction-branch2','-T_SOURCE',1,'-T_TARGET2',0,True);check('junction-shared-net','-T_TARGET1',0,'-T_TARGET2',0,True)
        doc.SaveAs(str(source))
    finally:doc.Close(False,'')
    before,after,guard=instrument(adapter,source,target,folder)
    path,edges,evidence,issues=native_paths(after);mapping={s['name']:s['handle'] for p in after['pages'] for s in p['symbols']};rows=[]
    for item in checks:
        a,ai=item['from'];b,bi=item['to'];observed=path((mapping[a],ai),(mapping[b],bi));passed=bool(observed)==item['expected'];rows.append({**item,'status':'PASS' if passed else 'FAIL','native_path':observed})
    preserved=all(guard[k] for k in ('source_file_unchanged','original_symbols_preserved','original_stroke_unions_preserved','original_texts_preserved','stored_design_geometry_and_styles_preserved'))
    result={'status':'PASS' if preserved and not issues and all(r['status']=='PASS' for r in rows) else 'FAIL','version':'V17.0.2.56','tier':'fresh-native-terminal-relationship-paths-in-instrumented-copy','checks':rows,'preservation':guard,'native_path_evidence':evidence,'native_relationship_coverage_issues':issues,'source':str(source),'probe_copy':str(target),'no_internal_symbol_short_inferred':True,'no_coordinate_connection_proof':True}
    (folder/'measurement-matrix-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8');return result
