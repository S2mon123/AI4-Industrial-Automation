"""User-facing minimal reproduction through the public CLI only; no direct COM."""
import argparse,hashlib,json,os,subprocess,sys,uuid,tomllib
from pathlib import Path

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);args=parser.parse_args();root=Path(__file__).resolve().parents[1];cfg=json.loads(Path(args.config).read_text('utf-8-sig'));workspace=Path(cfg['workspace']);prefix='reproduce-'+uuid.uuid4().hex[:8];folder=workspace/'plans'/prefix;folder.mkdir(parents=True,exist_ok=False);records=[]
    def call(operation,arguments):
        file=folder/(str(len(records))+'-'+operation+'.json');file.write_text(json.dumps(arguments,ensure_ascii=False,indent=2),'utf8')
        result=subprocess.run([sys.executable,str(root/'cli.py'),'--config',str(Path(args.config).resolve()),operation,'--args-file',str(file)],cwd=root,env={**os.environ,'PYTHONIOENCODING':'utf-8'},stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf8',timeout=1250)
        try:data=json.loads(result.stdout)
        except ValueError:raise RuntimeError('CLI did not return JSON: '+result.stderr[-1000:])
        records.append({'operation':operation,'arguments':arguments,'response':data});(folder/'reproduction-receipt.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),'utf8')
        if not data['ok']:raise RuntimeError(json.dumps(data['error'],ensure_ascii=False))
        if data['result'].get('state') in ('FAIL','UNKNOWN','BLOCKED'):raise RuntimeError(json.dumps(data['result'],ensure_ascii=False))
        return data['result']
    health=call('health',{});assert health['version']==tomllib.loads((root/'pyproject.toml').read_text('utf8'))['project']['version']
    call('database_capabilities',{})
    staged={}
    for role,relative in [('terminal','SYMBOL/MISC/P_TERM.SYM'),('signal','SYMBOL/MISC/SGSIGNAL.SYM')]:
        items=[];start=0
        while True:
            batch=call('native_assets',{'kind':'auxiliary_symbols','start':start,'limit':200});items.extend(batch['items']);start+=len(batch['items'])
            if start>=batch['total']:break
        asset=next(x for x in items if x['relative'].casefold()==relative.casefold())
        staged[role]=call('stage_native_asset',{'kind':'auxiliary_symbols','relative':asset['relative'],'sha256':asset['sha256'],'job_id':prefix+'-'+role})['result']['file']
    pages=[]
    for i,name,y in [(1,'-X_A',180),(2,'-X_B',100),(3,'-X_ISOLATED',100)]:
        pages.append({'id':'p'+str(i),'number':str(i),'title':'V17 native reproduction '+str(i),'symbols':[{'id':'s'+str(i),'device_id':'d'+str(i),'file':staged['terminal'],'name':name,'x_mm':100,'y_mm':y,'pins':[{'id':'out','index':3},{'id':'in','index':4}]}]})
    plan={'schema':'pcs-electrical-intent-1','title':'V17 minimal native terminal/signal reproduction','devices':[{'id':'d'+str(i),'tag':name} for i,name in [(1,'-X_A'),(2,'-X_B'),(3,'-X_ISOLATED')]],'pages':pages,'nets':[{'id':'shared'}],'connections':[{'id':'a-to-b','net_id':'shared','from':{'symbol_id':'s1','pin_id':'out'},'to':{'symbol_id':'s2','pin_id':'in'},'via_reference':{'file':staged['signal'],'signal_name':'EA_REPRO_NET','from_mm':[100,120],'to_mm':[100,180]}}]}
    plan_file=folder/'minimal-native-plan.json';plan_file.write_text(json.dumps(plan,ensure_ascii=False,indent=2),'utf8');plan_name=str(plan_file.relative_to(workspace));validation=call('validate_plan',{'filename':plan_name})
    built=call('build',{'filename':plan_name,'sha256':hashlib.sha256(plan_file.read_bytes()).hexdigest(),'source_hashes':validation['source_hashes'],'job_id':prefix+'-build'})
    project=Path(built['result']['file']) if built['result'].get('file') else workspace/'outputs'/(prefix+'-build')/'project.pro';source_sha=hashlib.sha256(project.read_bytes()).hexdigest()
    call('native_inspect',{'filename':str(project.relative_to(workspace)),'sha256':source_sha})
    def endpoint(page,name,pin,y):return {'page':page,'name':name,'position_mm':[100,y],'pin':pin}
    net_spec={'schema':'pcs-native-net-review-1','source':str(project.relative_to(workspace)),'source_sha256':source_sha,
              'connections':[{'id':'declared-cross-page','from':endpoint(1,'-X_A',3,180),'to':endpoint(2,'-X_B',4,100)}],
              'isolated_pairs':[{'id':'isolated-third-page','from':endpoint(1,'-X_A',3,180),'to':endpoint(3,'-X_ISOLATED',4,100)}]}
    net_file=folder/'minimal-net-review.json';net_file.write_text(json.dumps(net_spec,ensure_ascii=False,indent=2),'utf8')
    call('native_net_review',{'filename':str(net_file.relative_to(workspace)),'sha256':hashlib.sha256(net_file.read_bytes()).hexdigest(),'job_id':prefix+'-net-review'})
    call('export_lists',{'filename':str(project.relative_to(workspace)),'sha256':source_sha,'job_id':prefix+'-lists'})
    pdf=call('export_pdf',{'filename':str(project.relative_to(workspace)),'sha256':source_sha,'job_id':prefix+'-pdf','compact':True})
    call('disconnect',{})
    partial=any(r['response']['result'].get('state')=='PARTIAL' for r in records)
    print(json.dumps({'status':'PARTIAL' if partial else 'PASS','scope':'CLI transport, selected V17 native objects, saved/reopened three-page terminal/signal sample, native lists and PDF. Inspect topology and native relation receipts; this is not full workstation safety or arbitrary PLC macro acceptance.','project':str(project),'pdf':pdf['result']['file'],'receipt':str(folder/'reproduction-receipt.json')},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
