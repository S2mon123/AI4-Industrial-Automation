"""Focused fresh native electrical capture; stored text/style guards are separate."""
import hashlib,json,time
from pathlib import Path
from .native import items,invoke_out,connection_function

def capture(adapter,path,with_lists=True):
    import pythoncom
    doc=adapter._open(path);started=time.monotonic();pages=[]
    try:
        for i,p in enumerate(items(doc.Drawing.Pages,250),1):
            with (adapter.cfg.runtime/'electrical-capture-progress.jsonl').open('a',encoding='utf8') as stream:stream.write(json.dumps({'file_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'page':i,'elapsed_seconds':round(time.monotonic()-started,3)})+'\n')
            symbols=[]
            for s in items(p.Symbols,5000):
                kind=int(s.SymbolType1);ref=s.Reference if kind==10 else None
                symbols.append({'handle':int(s.Handle),'name':str(s.FullName),'library':str(s.LibType.Name),'source_function_id':str(s.ApplicationDataReadString('EngiAxisReference','SourceFunctionId','')),'type':str(s.SymbolTexts.TypeText.Value),'article':str(s.SymbolTexts.ArticleText.Value),'position_mm':[v/1000 for v in invoke_out(s,'GetPosition',[pythoncom.VT_I4]*3)],'rotation':int(s.Rotation),'symbol_type':kind,'component_group':int(s.ComponentGroupNo),'component_position':int(s.ComponentPosNo),'state':int(s.State),'with_reference':bool(s.WithReference),'reference_text_layout':{'value':str(ref.Value)} if ref is not None else None,'pins':[{'index':j,'name':str(c.PinName),'function':connection_function(c),'electrical':bool(c.IsElectrical),'position_mm':[v/1000 for v in invoke_out(c,'GetPosition',[pythoncom.VT_I4]*3)]} for j,c in enumerate(items(s.Connections,2048))]})
            lines=[{'handle':int(l.Handle),'electrical':bool(l.IsElectrical),'points_mm':[[v/1000 for v in invoke_out(pt,'GetPosition',[pythoncom.VT_I4]*3)] for pt in items(l.Points,1000)]} for l in items(p.Lines,10000)]
            pages.append({'page':i,'number':str(p.PageNumber),'title':str(p.Title),'page_function':int(p.PageFunction),'symbols':symbols,'lines':lines,'texts':[]})
        result={'file':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'pages':pages,'capture_scope':'single-open-document','capture_profile':'native-electrical-focused-1','display_text_layout_native_read':False,'text_and_graphic_style_guard':'Independent source-bound stored-record comparison; no text geometry inferred from native capture.'}
        if with_lists:result['native_lists']=adapter._lists_document(doc,path,{s['handle']:s for p in pages for s in p['symbols']})['lists']
        return result
    finally:doc.Close(False,'')
