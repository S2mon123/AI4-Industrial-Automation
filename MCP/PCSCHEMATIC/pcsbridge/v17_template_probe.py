"""Fixed V17 factory-template project creation and saved/reopened readback."""
import hashlib,json,shutil
from .native import items

def probe(adapter,folder):
    adapter.connect();adapter.cfg.writable();rows=[]
    templates=[('normal',0,'STANDARD/Template/Normal/PCSA3Hbasic.std'),('parts',4,'STANDARD/Template/PartsList/PCSpartsList1.std'),('plc',9,'STANDARD/Template/PLCList/PCSplc1.std')]
    for kind,function,relative in templates:
        source=adapter.cfg.executable.parent/relative;digest=hashlib.sha256(source.read_bytes()).hexdigest();target=folder/('v17-'+kind+'-template.pro')
        try:
            # STD and PRO use the vendor project format. The native application
            # opens a private byte-for-byte copy and performs the V17 save.
            shutil.copyfile(source,target);doc=adapter._open(target)
            try:
                expected=[{'number':str(p.PageNumber),'page_function':int(p.PageFunction),'symbols':int(p.Symbols.Count),'texts':int(p.Texts.Count),'lines':int(p.Lines.Count)} for p in items(doc.Drawing.Pages,10)]
                doc.Saved=False;doc.SaveAs(str(target))
            finally:doc.Close(False,'')
            doc=adapter._open(target)
            try:actual=[{'number':str(p.PageNumber),'page_function':int(p.PageFunction),'symbols':int(p.Symbols.Count),'texts':int(p.Texts.Count),'lines':int(p.Lines.Count)} for p in items(doc.Drawing.Pages,10)]
            finally:doc.Close(False,'')
            passed=actual==expected and len(actual)==1 and actual[0]['page_function']==function and hashlib.sha256(source.read_bytes()).hexdigest()==digest
            rows.append({'kind':kind,'status':'PASS' if passed else 'FAIL','source_relative':relative,'source_sha256':digest,'source_unchanged':hashlib.sha256(source.read_bytes()).hexdigest()==digest,'file':str(target),'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'reopened_pages':actual})
        except Exception as e:rows.append({'kind':kind,'status':'BLOCKED','error':str(e),'source_relative':relative})
    result={'status':'PASS' if all(r['status']=='PASS' for r in rows) else 'PARTIAL','version':'V17.0.2.56','templates':rows,'file':str(folder/'v17-normal-template.pro'),'scope':'Creation of separate editable native projects from V17-shipped normal, parts and PLC templates, then save/close/reopen. Insertion into an existing project and automatic report regeneration remain separate, unverified capabilities.'}
    (folder/'v17-template-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8');return result
