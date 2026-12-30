"""Small, independent 0.6.5 reproduction through the public CLI only."""
import argparse,hashlib,json,os,subprocess,sys,uuid
from pathlib import Path

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);args=parser.parse_args()
    root=Path(__file__).resolve().parents[1];config=Path(args.config).resolve();cfg=json.loads(config.read_text('utf-8-sig'));ws=Path(cfg['workspace'])
    prefix='capabilities-'+uuid.uuid4().hex[:8];folder=ws/'plans'/prefix;folder.mkdir(parents=True,exist_ok=False);records=[]
    def call(operation,arguments):
        request=folder/(str(len(records))+'-'+operation+'.json');request.write_text(json.dumps(arguments,ensure_ascii=False,indent=2),'utf8')
        completed=subprocess.run([sys.executable,'-B',str(root/'cli.py'),'--config',str(config),operation,'--args-file',str(request)],cwd=root,env={**os.environ,'PYTHONIOENCODING':'utf-8'},capture_output=True,text=True,encoding='utf8',timeout=1250)
        response=json.loads(completed.stdout);records.append({'operation':operation,'arguments':arguments,'response':response})
        (folder/'public-cli-receipt.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),'utf8')
        if not response['ok']:raise RuntimeError(json.dumps(response['error'],ensure_ascii=False))
        value=response['result']
        if value.get('state') in ('FAIL','BLOCKED','UNKNOWN'):raise RuntimeError(json.dumps(value.get('error',value),ensure_ascii=False))
        return value
    def plan(name,value):
        path=folder/(name+'.json');path.write_text(json.dumps(value,ensure_ascii=False,indent=2),'utf8')
        return {'filename':str(path.relative_to(ws)),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'job_id':prefix+'-'+name}
    health=call('health',{})
    if health.get('version')!='0.6.6' or not health.get('workspace'):raise RuntimeError('Expected configured 0.6.6 candidate.')
    assets=[];start=0
    while True:
        batch=call('native_assets',{'kind':'pneumatic_symbols','start':start,'limit':200});assets.extend(batch['items']);start+=len(batch['items'])
        if start>=batch['total']:break
    chosen={};pins={}
    for role,file in [('filter','8-5-1.SYM'),('cylinder','6-5-2-1.SYM')]:
        relative='SYMBOL/IECPNEU/'+file;matches=[v for v in assets if v['relative'].casefold()==relative.casefold()]
        if len(matches)!=1:raise RuntimeError('Required selected-V17 teaching symbol is unavailable: '+relative)
        asset=matches[0];chosen[role]=asset
        staged=call('stage_native_asset',{'kind':'pneumatic_symbols','relative':asset['relative'],'sha256':asset['sha256'],'job_id':prefix+'-'+role})['result']
        library=call('native_library',{'filename':staged['file']})
        if library['pins']!=2 or not all(p['conducting'] for p in library['pin_details']):raise RuntimeError('Teaching fixture requires exactly two verified native conducting ports.')
        pins[role]=library['pin_details']
    symbols=[]
    for id,role,xy in [('F1','filter',[80,140]),('F2','filter',[240,140]),('A1','cylinder',[160,210])]:
        asset=chosen[role];symbols.append({'id':id,'name':'-'+id,'relative':asset['relative'],'sha256':asset['sha256'],'position_mm':xy})
    def end(id,role,index):return {'symbol_id':id,'pin':index,'expected_name':pins[role][index]['name']}
    def pos(xy,role,index):return [round(a+b,3) for a,b in zip(xy,pins[role][index]['position_mm'][:2])]
    left=pos([80,140],'filter',1);right=pos([240,140],'filter',0);a=pos([160,210],'cylinder',0);b=pos([160,210],'cylinder',1)
    gas={'schema':'pcs-pneumatic-diagram-1','title':'Native IECPNEU port calibration; not a functional pneumatic station','symbols':symbols,'connections':[{'id':'left-path','from':end('F1','filter',1),'to':end('A1','cylinder',0),'via_mm':[[120,left[1]],[120,240],[a[0],240]]},{'id':'right-path','from':end('F2','filter',0),'to':end('A1','cylinder',1),'via_mm':[[200,right[1]],[200,240],[b[0],240]]}],'isolated_pairs':[{'id':'separate-paths','from':end('F1','filter',1),'to':end('A1','cylinder',1)},{'id':'no-inferred-internal-filter-path','from':end('F1','filter',0),'to':end('F1','filter',1)}]}
    pneumatic=call('create_pneumatic_diagram',plan('pneumatic',gas))
    mechanical={'schema':'pcs-mechanical-layout-1','title':'Native teaching envelopes - no selected real enclosure','items':[{'tag':'TEACH-A','kind':'teaching_envelope','position_mm':[30,100],'dimensions_mm':[40,60],'provenance':'Explicit generic teaching envelope, not manufacturer data'},{'tag':'TEACH-B','kind':'teaching_envelope','position_mm':[100,100],'dimensions_mm':[50,40],'provenance':'Explicit generic teaching envelope, not manufacturer data'},{'tag':'TEACH-RAIL','kind':'teaching_rail','position_mm':[20,110],'dimensions_mm':[150,35],'provenance':'Teaching-only rail outline, not a certified DIN profile or mounting specification'}]}
    layout=call('create_mechanical_layout',plan('mechanical',mechanical))
    for kind,built in [('pneumatic',pneumatic),('mechanical',layout)]:
        result=built['result'];source=Path(result['file']);filename=str(source.relative_to(ws))
        call('native_inspect',{'filename':filename,'sha256':result['sha256'],'detail':True})
        call('export_design_inventory',{'filename':filename,'sha256':result['sha256'],'job_id':prefix+'-'+kind+'-inventory'})
        call('export_pdf',{'filename':filename,'sha256':result['sha256'],'job_id':prefix+'-'+kind+'-pdf','compact':True})
    call('disconnect',{})
    status='PASS' if all(r['response']['result'].get('state','PASS')=='PASS' for r in records) else 'PARTIAL'
    print(json.dumps({'status':status,'version':health['version'],'mechanical':layout['result']['file'],'pneumatic':pneumatic['result']['file'],'receipt':str(folder/'public-cli-receipt.json'),'scope':'Independent public-CLI native mechanical envelopes, selected native pneumatic ports, two positive/two isolation checks, save/reopen, actual PDF and fresh lists. No flow simulation, procurement or native formula-page refresh is claimed.'},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
