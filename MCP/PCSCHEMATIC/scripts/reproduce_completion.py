"""Independent V17 completion sample via public CLI only, no old user project."""
import argparse,hashlib,json,os,subprocess,sys,uuid
from pathlib import Path

def main():
    sys.stdout.reconfigure(encoding='utf8')
    parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);args=parser.parse_args()
    root=Path(__file__).resolve().parents[1];config=Path(args.config).resolve();cfg=json.loads(config.read_text('utf-8-sig'));ws=Path(cfg['workspace'])
    prefix='completion-'+uuid.uuid4().hex[:8];folder=ws/'plans'/prefix;folder.mkdir(parents=True,exist_ok=False);records=[]
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    def call(operation,arguments,allow_error=False):
        req=folder/(str(len(records))+'-'+operation+'.json');req.write_text(json.dumps(arguments,ensure_ascii=False,indent=2),'utf8')
        proc=subprocess.run([sys.executable,'-B',str(root/'cli.py'),'--config',str(config),operation,'--args-file',str(req)],cwd=root,capture_output=True,env={**os.environ,'PYTHONIOENCODING':'utf-8'},timeout=1250)
        data=json.loads(proc.stdout.decode('utf8'));records.append({'operation':operation,'arguments':arguments,'response':data})
        (folder/'public-cli-receipt.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),'utf8')
        if not data['ok'] or data.get('result',{}).get('state') in ('FAIL','UNKNOWN','BLOCKED'):
            if allow_error:return None
            raise RuntimeError(json.dumps(data,ensure_ascii=False))
        return data['result']
    def plan(name,value):
        p=folder/(name+'.json');p.write_text(json.dumps(value,ensure_ascii=False,indent=2),'utf8')
        return {'filename':str(p.relative_to(ws)),'sha256':digest(p),'job_id':prefix+'-'+name}
    def inventory(kind):
        start=0;rows=[]
        while True:
            batch=call('native_assets',{'kind':kind,'start':start,'limit':200});rows+=batch['items'];start+=len(batch['items'])
            if start>=batch['total']:return rows
    def pick(rows,relative):
        found=[r for r in rows if r['relative'].casefold()==relative.casefold()]
        if len(found)!=1:raise RuntimeError('Required selected-V17 asset is missing/ambiguous: '+relative)
        return {'relative':found[0]['relative'],'sha256':found[0]['sha256']}
    health=call('health',{});assert health['version']=='0.6.6'
    pneumatic=inventory('pneumatic_symbols');headers=inventory('page_headers');electrical=inventory('electrical_symbols')
    coil=pick(electrical,'SYMBOL/EN60617/07-15-01.SYM');staged=call('stage_native_asset',{'kind':'electrical_symbols',**coil,'job_id':prefix+'-coil'})['result']
    baseline={'schema':'pcs-electrical-intent-1','title':'V17 native feature reproduction - isolated teaching data','devices':[{'id':'Y1','tag':'-Y1'}],'pages':[{'id':'p1','number':'1','title':'Actual native coil identity; no PLC program or field control','symbols':[{'id':'y1','device_id':'Y1','file':staged['file'],'name':'-Y1','x_mm':100,'y_mm':150,'pins':[]}]}],'nets':[],'connections':[]}
    request=plan('baseline',baseline);validation=call('validate_plan',{'filename':request['filename']});request['source_hashes']=validation['source_hashes'];built=call('build',request)['result'];source=Path(built['file'])
    header={'kind':'page_headers',**pick(headers,'SYMBOL/HEAD/PCSA3Hbasic.SYM')}
    asset=lambda stem:pick(pneumatic,'SYMBOL/IECPNEU/'+stem+'.SYM')
    symbol=lambda id,file,xy,**kw:{'id':id,'name':'-'+id,**asset(file),'position_mm':xy,**kw}
    symbols=[symbol('P1','8-1-1-2',[80,100]),symbol('F1','8-5-1',[120,100]),symbol('V1','7-2-2-81',[165,150],scale=2,assembly={'profile':'v17-stock-monostable-52-v1','spring':asset('9-2-2-2'),'solenoid':asset('9-2-3-11'),'coil_tag':'-Y1'}),symbol('A1','6-5-2-1',[160,225],rotation=1800),symbol('R1','8-2-9',[145,95],rotation=2700),symbol('R2','8-2-9',[190,95],rotation=2700)]
    labels={'P1':[65,100],'F1':[107,90],'A1':[180,231],'R1':[133,90],'R2':[178,90]}
    for s in symbols:
        if s['id'] in labels:s['name_text_mm']=labels[s['id']]
    endpoint=lambda id,pin,name:{'symbol_id':id,'pin':pin,'expected_name':name}
    def edge(id,a,b,via=None):
        row={'id':id,'from':endpoint(*a),'to':endpoint(*b)}
        if via is not None:row['via_mm']=via
        return row
    gas={'schema':'pcs-pneumatic-diagram-1','title':'Native monostable5/2 teaching circuit - no fluid simulation','page_title':'Pneumatic5/2 circuit','source':str(source.relative_to(ws)),'source_sha256':digest(source),'page_header':header,'symbols':symbols,'connections':[edge('source-filter',('P1',0,'1'),('F1',0,'1'),[]),edge('filter-supply',('F1',1,'2'),('V1',2,'1'),[[155,100]]),edge('work-A',('V1',0,'2'),('A1',1,'2'),[]),edge('work-B',('V1',3,'4'),('A1',0,'1'),[[160,180],[170,180]]),edge('exhaust-R',('V1',1,'3'),('R1',0,'1'),[[150,125],[145,125]]),edge('exhaust-S',('V1',4,'5'),('R2',0,'1'),[[160,120],[190,120]])],'isolated_pairs':[edge('work-tubes-isolated',('V1',0,'2'),('V1',3,'4')),edge('exhaust-tubes-isolated',('V1',1,'3'),('V1',4,'5'))]}
    result=call('create_pneumatic_diagram',plan('pneumatic',gas))['result'];source=Path(result['file'])
    # Real catalog records are queried, never synthesized. A custom installation
    # may not have these teaching records: keep the generic result and say PARTIAL.
    articles=['4025515150923','6940408100312','4011209274303'];selected=[]
    for article in articles:
        detail=call('component_details',{'article':article},allow_error=True)
        if detail:selected.append((article,detail))
    layout_items=[]
    for index,(article,detail) in enumerate(selected):layout_items.append({'tag':['-G1','-PLC1','-K1'][articles.index(article)],'kind':'catalog_envelope','article':article,'scale':.65})
    if not layout_items:layout_items=[{'tag':'TEACH-ENVELOPE','kind':'teaching_envelope','dimensions_mm':[60,80],'provenance':'Explicit teaching envelope; no actual component/model'}]
    layout_items.append({'tag':'TEACH-RAIL','kind':'teaching_rail','position_mm':[30,160],'dimensions_mm':[220,35],'provenance':'Teaching rail envelope only; not a selected mounting profile'})
    layout={'schema':'pcs-mechanical-layout-1','title':'Native catalog/teaching layout - mounting data pending','page_title':'Cabinet overview','source':str(source.relative_to(ws)),'source_sha256':digest(source),'page_header':header,'autoplace':{'origin_mm':[40,150],'width_mm':230,'item_gap_mm':20,'row_gap_mm':25},'items':layout_items}
    result=call('create_mechanical_layout',plan('layout',layout))['result'];source=Path(result['file'])
    if selected:
        expected=[str(detail['record'][detail['provenance']['type_field']]) for article,detail in selected]
        report={'schema':'pcs-native-report-refresh-1','source':str(source.relative_to(ws)),'source_sha256':digest(source),'reports':[{'kind':'parts','header':'SYMBOL/HEAD/PCSPartslist1.SYM','sha256':pick(headers,'SYMBOL/HEAD/PCSPartslist1.SYM')['sha256'],'required_values':expected,'expected_quantities':{a:'1' for a,d in selected}}]}
        result=call('regenerate_reports',plan('reports',report))['result'];source=Path(result['file'])
    call('native_inspect',{'filename':str(source.relative_to(ws)),'sha256':digest(source),'detail':True})
    call('export_design_inventory',{'filename':str(source.relative_to(ws)),'sha256':digest(source),'job_id':prefix+'-inventory'})
    pdf=call('export_pdf',{'filename':str(source.relative_to(ws)),'sha256':digest(source),'job_id':prefix+'-pdf','compact':True})['result']
    call('disconnect',{})
    status='PASS' if len(selected)==3 and all(r['response'].get('ok') and r['response'].get('result',{}).get('state','PASS')=='PASS' for r in records) else 'PARTIAL'
    print(json.dumps({'status':status,'version':'0.6.6','native_project':str(source),'native_project_sha256':digest(source),'pdf':pdf['file'],'catalog_teaching_records_found':len(selected),'receipt':str(folder/'public-cli-receipt.json'),'scope':'Independent from-blank public-CLI feature reproduction: native coil identity, monostable5/2 CAD port circuit, native layout and native parts report. It is not the complete PLC station, fluid solver or field/cabinet safety acceptance.'},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
