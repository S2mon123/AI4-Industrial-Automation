import hashlib
import json
import shutil
import time
import uuid
from pathlib import Path
from . import __version__,offline
from .config import Config
from .discovery import discover
from .errors import BridgeError
from .plans import validate
from .protocol import NativeClient

class Service:
    def __init__(self,config=None):
        from .runtime_identity import RuntimeIdentity
        self.identity=RuntimeIdentity();self.config_file=config;self.cfg=None;self.native=None;self.database=None
    def db(self):
        if self.database is None:
            from .database import ComponentDatabase
            self.database=ComponentDatabase(self.config())
        return self.database
    def config(self):
        if self.cfg is None:self.cfg=Config.load(self.config_file)
        return self.cfg
    def client(self):
        if self.native is None:self.native=NativeClient(self.config())
        return self.native
    def close(self):
        if self.native:self.native.close();self.native=None
    def call(self,operation,**args):
        request_id=uuid.uuid4().hex;start=time.monotonic()
        try:
            self.identity.check()
            from .contracts import validate_request
            validate_request(operation,args)
            result=self.execute(operation,**args)
            response={'ok':True,'request_id':request_id,'result':result,'runtime_source_sha256':self.identity.loaded['source_sha256']}
        except BridgeError as e:response={'ok':False,'request_id':request_id,'error':e.as_dict()}
        except (ValueError,TypeError,KeyError,OSError) as e:
            response={'ok':False,'request_id':request_id,'error':{'code':'INVALID_ARGUMENT' if not isinstance(e,OSError) else 'IO_ERROR','message':str(e),'details':{},'retryable':False}}
        if self.cfg:
            log={'request_id':request_id,'operation':operation,'ok':response['ok'],'elapsed_ms':round((time.monotonic()-start)*1000),
                 'error_code':response.get('error',{}).get('code')}
            with (self.cfg.runtime/'operations.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(log)+'\n')
        return response
    def read(self,filename):
        f=self.config().path(filename)
        if not f.is_file() or f.stat().st_size>offline.LIMIT:raise BridgeError('RESOURCE_LIMIT','Expected a PRO file up to 24 MB.')
        return offline.parse(f.read_bytes())
    def write_job(self,key,operation,inputs,action,sources=None):
        from .jobs import Jobs
        return Jobs(self.config()).run(key,operation,inputs,action,sources)
    def execute(self,operation,**a):
        if operation=='health':
            try:
                cfg=self.config();d=discover(cfg)
                from .native_report_module import verified_binary
                try:
                    _,module=verified_binary();module_health={'status':'PASS','role':module['role'],'sha256':module['sha256'],'source_sha256':module['source_sha256'],'loaded_in_vendor':False}
                except (BridgeError,OSError,ValueError,KeyError) as e:module_health={'status':'BLOCKED','diagnostic':e.as_dict() if isinstance(e,BridgeError) else {'message':str(e)},'loaded_in_vendor':False}
                return {'version':__version__,'transport_ready':True,'workspace':str(cfg.workspace),
                        'native_report_module':module_health,
                        'default_read_only':not cfg.allow_write,'native_session':False,
                        'worker_running':bool(self.native and self.native.process and self.native.process.poll() is None),
                        'native_session_note':'Health is passive; use connect for a current COM round trip.', 'discovery':d}
            except BridgeError as e:return {'version':__version__,'transport_ready':True,'native_session':False,'workspace':False,'diagnostic':e.as_dict()}
        cfg=self.config()
        if operation=='discover':return discover(cfg)
        if operation=='database_schema':return self.db().schema()
        if operation=='components_search':
            return self.db().search(a['field'],a['value'],match=a.get('match','exact'),limit=a.get('limit',20),columns=a.get('columns'))
        if operation=='component_details':return self.db().component(a['article'],a.get('symbol_index',0),a.get('symbol_file'))
        if operation=='native_database':return self.client().call('database_info')
        if operation=='regenerate_reports':
            from .capability_plans import read_plan
            from .report_refresh import prepare
            file,spec=read_plan(cfg,a['filename'],a['sha256']);reports,sources=prepare(spec,cfg);sources['__plan__']=(file,a['sha256'])
            def refresh(context):
                return context.native(self.client(),'regenerate_reports',{'source':str(context.sources['project']),'reports':reports,'files':{k:str(v) for k,v in context.sources.items() if k not in ('project','__plan__')},'target':str(context.target/'project.pro')})
            return self.write_job(a['job_id'],operation,{'plan_sha256':a['sha256'],'reports':reports},refresh,sources)
        if operation in ('create_mechanical_layout','create_pneumatic_diagram'):
            from .capability_plans import read_plan,mechanical,pneumatic
            file,plan=read_plan(cfg,a['filename'],a['sha256'])
            if operation=='create_mechanical_layout':
                prepared,sources=mechanical(plan,self.db() if any(isinstance(i,dict) and i.get('kind')=='catalog_envelope' for i in plan.get('items',[])) else None,cfg)
                action_name='mechanical_layout'
            else:
                prepared,sources=pneumatic(plan,cfg);action_name='pneumatic_diagram'
            sources['__plan__']=(file,a['sha256'])
            def create(context):
                files={key:str(path) for key,path in context.sources.items() if key!='__plan__'}
                return context.native(self.client(),action_name,{'plan':prepared,'files':files,'target':str(context.target/'project.pro')})
            return self.write_job(a['job_id'],operation,{'plan_sha256':a['sha256'],'prepared_plan':prepared},create,sources)
        if operation=='export_design_inventory':
            source=cfg.path(a['filename'])
            if source.suffix.lower()!='.pro' or source.stat().st_size>offline.LIMIT:raise BridgeError('FORMAT_UNSUPPORTED','PRO file up to 24 MB is required.')
            def inventory(context):
                from .inventory import export
                snapshot=context.native(self.client(),'capture',{'path':str(context.sources['project'])})
                if snapshot['sha256']!=a['sha256']:raise BridgeError('STALE_SOURCE','Fresh native capture differs from the reviewed project.')
                (context.target/'native-inventory-capture.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),'utf8')
                return export(context.target,snapshot)
            return self.write_job(a['job_id'],operation,{'source_sha256':a['sha256']},inventory,{'project':(source,a['sha256'])})
        if operation=='feature_probe':
            def probe(context):return context.native(self.client(),'feature_probe',{'folder':str(context.target)})
            return self.write_job(a['job_id'],operation,{'scope':'fixed-supported-V17-API-probes'},probe)
        if operation=='signal_probe':
            def probe(context):return context.native(self.client(),'signal_probe',{'folder':str(context.target)})
            return self.write_job(a['job_id'],operation,{'scope':'fixed-V17-three-page-signal-positive-negative-probe'},probe)
        if operation=='routing_probe':
            def probe(context):return context.native(self.client(),'routing_probe',{'folder':str(context.target)})
            return self.write_job(a['job_id'],operation,{'scope':'fixed-V17-terminal-crossing-and-rotation-probe'},probe)
        if operation=='fanout_probe':
            def probe(context):return context.native(self.client(),'fanout_probe',{'folder':str(context.target)})
            return self.write_job(a['job_id'],operation,{'scope':'fixed-V17-one-source-two-destinations-one-isolated-signal-test'},probe)
        if operation=='native_connection_probe':
            def probe(context):return context.native(self.client(),'native_connection_probe',{'folder':str(context.target)})
            return self.write_job(a['job_id'],operation,{'scope':'fixed-V17-direct-contact-list2-and-native-pair-test'},probe)
        if operation=='native_template_probe':
            def probe(context):return context.native(self.client(),'native_template_probe',{'folder':str(context.target)})
            return self.write_job(a['job_id'],operation,{'scope':'fixed-V17-shipped-normal-parts-PLC-page-template-load-save-reopen'},probe)
        if operation=='native_measurement_matrix':
            def probe(context):return context.native(self.client(),'native_measurement_matrix',{'folder':str(context.target)})
            return self.write_job(a['job_id'],operation,{'scope':'fixed-V17-native-wire-signal-fanout-crossover-junction-controls'},probe)
        if operation=='database_capabilities':
            from .database_capabilities import capabilities
            return capabilities(cfg)
        if operation=='native_assets':
            from .v17_assets import inventory
            return inventory(cfg,a['kind'],a.get('start',0),a.get('limit',50))
        if operation=='stage_native_asset':
            cfg.writable()
            from .v17_assets import choose
            source,item,installation=choose(cfg,a['kind'],a['relative'],a['sha256'])
            def stage(context):
                target=context.target/source.name;data=context.sources['asset'].read_bytes()
                if hashlib.sha256(data).hexdigest()!=item['sha256']:raise BridgeError('STALE_SOURCE','Frozen native asset differs.')
                target.write_bytes(data);(context.target/'asset-provenance.json').write_text(json.dumps({'asset':item,'installation':installation},ensure_ascii=False,indent=2),'utf8')
                return {'status':'PASS','file':str(target.relative_to(cfg.workspace)),'sha256':item['sha256'],'provenance':item,'native_load_verified':False}
            return self.write_job(a['job_id'],operation,{'kind':a['kind'],'relative':item['relative'],'sha256':a['sha256']},stage,{'asset':(source,a['sha256'])})
        if operation=='stage_device':
            cfg.writable()
            from .catalog_devices import prepare,stage
            if not isinstance(a['name'],str) or not 1<=len(a['name'])<=120:raise BridgeError('INVALID_ARGUMENT','Explicit device tag is required.')
            details,coverage=prepare(self.db(),a['article'],a['placements']);sources={}
            for p,d in zip(a['placements'],details):
                sources['symbol:'+str(p['symbol_index'])]=(Path(d['symbol_file']),d['symbol_sha256'])
                sources['database']=(Path(d['provenance']['snapshot']),d['provenance']['source_sha256'])
                for m in d['binding'].get('macro_sources',[]):sources['macro:'+m['sha256']]=(Path(m['path']),m['sha256'])
            def action(context):return stage(cfg,context,a['name'],a['placements'],details,coverage,self.db())
            return self.write_job(a['job_id'],operation,{'article':a['article'],'name':a['name'],'placements':a['placements'],'database_sha256':details[0]['provenance']['source_sha256'],'record_sha256':details[0]['binding']['record_sha256']},action,sources)
        if operation=='stage_component':
            cfg.writable();detail=self.db().component(a['article'],a.get('symbol_index',0),a.get('symbol_file'))
            import math
            for field in ('x_mm','y_mm'):
                if type(a.get(field)) not in (int,float) or not math.isfinite(a[field]) or abs(a[field])>10000:raise BridgeError('INVALID_ARGUMENT','Finite x_mm/y_mm within 10000 mm are required.')
            if not isinstance(a.get('name'),str) or not 1<=len(a['name'])<=160:raise BridgeError('INVALID_ARGUMENT','Device name must be 1-160 characters.')
            def stage(context):
                folder=context.target
                data=context.sources['symbol'].read_bytes()
                if hashlib.sha256(data).hexdigest()!=detail['symbol_sha256']:raise BridgeError('STALE_SOURCE','Selected symbol changed.')
                target=folder/'component.sym';target.write_bytes(data)
                meta=detail['provenance'];row=detail['record']
                spec={'id':'component','file':str(target.relative_to(cfg.workspace)),'name':a['name'],
                      'x_mm':a['x_mm'],'y_mm':a['y_mm'],'article':row[meta['article_field']],
                      'type':row[meta['type_field']],'pin_names':detail['pin_names'],'component_binding':detail['binding']}
                plan={'title':'Catalog component placement','pages':[{'number':'1','title':'Verified catalog symbol','symbols':[spec]}]}
                file=folder/'design.json';file.write_text(json.dumps(plan,ensure_ascii=False,indent=2),'utf8')
                (folder/'component-provenance.json').write_text(json.dumps(detail,ensure_ascii=False,indent=2),'utf8')
                return {'plan':str(file.relative_to(cfg.workspace)),'sha256':hashlib.sha256(file.read_bytes()).hexdigest(),
                        'validation':validate(plan,cfg,self.db()),'component':detail}
            return self.write_job(a['job_id'],operation,{'database_sha256':detail['provenance']['source_sha256'],'symbol_sha256':detail['symbol_sha256'],
                                'article':a['article'],'symbol_index':detail['symbol_index'],'symbol_file':a.get('symbol_file'),'name':a['name'],'x_mm':a['x_mm'],'y_mm':a['y_mm']},stage,
                                  {'symbol':(Path(detail['symbol_file']),detail['symbol_sha256']),
                                   'database':(Path(detail['provenance']['snapshot']),detail['provenance']['source_sha256'])})
        if operation=='connect':return self.client().call('connect')
        if operation=='disconnect':
            self.close();return {'native_session':False,'owned_bridge_cleaned':True}
        if operation=='project':return offline.summary(self.read(a['filename']))
        if operation in ('page','records'):
            d=self.read(a['filename'])
            if d['sha256']!=a['sha256']:raise BridgeError('STALE_SOURCE','Source SHA-256 changed.')
            page=a['page'];start=a.get('start',0);limit=a.get('limit',100)
            if type(page) is not int or not 1<=page<=len(d['pages']) or type(start) is not int or start<0 or type(limit) is not int or not 1<=limit<=200:
                raise BridgeError('INVALID_ARGUMENT','Page/range outside limits.')
            if operation=='page':
                r=offline.primitives(d,page);rows=r['instances' if a.get('instances',False) else 'entities']
                return {'total':len(rows),'items':rows[start:start+limit],'issues':r['issues'][:100],'coverage':r['coverage'],'tier':r['tier']}
            kind=a.get('kind','.con')
            if not isinstance(kind,str) or len(kind)>100 or not kind.startswith('.'):raise BridgeError('INVALID_ARGUMENT','Expected a record tag.')
            rows=[{'line':i,'fields':v} for i,v in d['pages'][page-1]['records'] if v[0]==kind]
            return {'total':len(rows),'items':rows[start:start+limit],'tier':'offline-raw-records'}
        if operation=='library_files':
            root=cfg.executable.parent if cfg.executable else cfg.roots[0] if cfg.roots else None
            if not root:raise BridgeError('INSTALLATION_REQUIRED','Select an installation root.')
            rows=[]
            for f in (root/'SYMBOL').rglob('*'):
                if f.is_file() and f.suffix.lower()=='.sym':
                    if len(rows)>=20000:raise BridgeError('RESOURCE_LIMIT','Library count limit.')
                    rows.append({'file':str(f.relative_to(root)),'size':f.stat().st_size})
            start=a.get('start',0);limit=a.get('limit',100)
            if type(start) is not int or start<0 or type(limit) is not int or not 1<=limit<=200:raise BridgeError('INVALID_ARGUMENT','Invalid range.')
            return {'total':len(rows),'items':rows[start:start+limit],'tier':'library-file-discovery'}
        if operation=='native_library':return self.client().call('library',{'path':str(cfg.path(a['filename']))})
        if operation in ('native_inspect','native_lists','native_capture','native_verify'):
            source=cfg.path(a['filename'])
            if source.suffix.lower()!='.pro':raise BridgeError('FORMAT_UNSUPPORTED','PRO file required.')
            frozen=source.read_bytes();source_hash=hashlib.sha256(frozen).hexdigest()
            if a.get('sha256') is not None and a['sha256']!=source_hash:raise BridgeError('STALE_SOURCE','Source PRO changed before native read.')
            # Never open the source: even native reads run on a task-owned disposable copy.
            folder=cfg.runtime/'inspections'/uuid.uuid4().hex;folder.mkdir(parents=True)
            path=folder/source.name;path.write_bytes(frozen)
            native_action='inspect' if operation=='native_inspect' else 'lists' if operation=='native_lists' else 'capture'
            if operation=='native_verify':
                reviewed_file=cfg.path(a['intent_file']);reviewed_bytes=reviewed_file.read_bytes()
                if hashlib.sha256(reviewed_bytes).hexdigest()!=a['intent_sha256']:raise BridgeError('STALE_SOURCE','Reviewed electrical intent changed.')
                reviewed=json.loads(reviewed_bytes.decode('utf-8-sig'));checked=validate(reviewed,cfg)
                if reviewed.get('schema')!='pcs-electrical-intent-1' or checked['semantics']['status']!='VALID':raise BridgeError('INVALID_INTENT','Native verification requires supported electrical intent.')
            result=self.client().call(native_action,{'path':str(path),'detail':a.get('detail',False)})
            result['source_pro_sha256']=source_hash;result['source_pro']=str(source)
            if hashlib.sha256(source.read_bytes()).hexdigest()!=source_hash:raise BridgeError('STALE_SOURCE','Original PRO changed during native read.')
            if operation in ('native_capture','native_verify'):
                capture_file=folder/'native-snapshot.json';capture_file.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
                receipt={'file':str(capture_file),'sha256':hashlib.sha256(capture_file.read_bytes()).hexdigest(),'source_pro_sha256':source_hash,'tier':'fresh-native-capture'}
                if operation=='native_verify':
                    from .topology import compare_intent
                    verdict=compare_intent(reviewed,result);verdict['native_read_this_call']=True
                    return {'capture':receipt,'verification':verdict}
                result['capture_artifact']=receipt
            return result
        if operation=='verify_snapshot':
            intent_file=cfg.path(a['intent_file']);snapshot_file=cfg.path(a['snapshot_file'])
            intent_raw=intent_file.read_bytes();snapshot_raw=snapshot_file.read_bytes()
            if hashlib.sha256(intent_raw).hexdigest()!=a['intent_sha256'] or hashlib.sha256(snapshot_raw).hexdigest()!=a['snapshot_sha256']:raise BridgeError('STALE_SOURCE','Intent or snapshot bytes differ from reviewed digests.')
            plan=json.loads(intent_raw.decode('utf-8-sig'));snapshot=json.loads(snapshot_raw.decode('utf-8-sig'))
            validation=validate(plan,cfg)
            if plan.get('schema')!='pcs-electrical-intent-1' or validation['semantics']['status']!='VALID':raise BridgeError('INVALID_INTENT','Offline snapshot review needs supported electrical intent.')
            from .topology import compare_intent
            result=compare_intent(plan,snapshot)
            result['input_evidence']={'intent_sha256':a['intent_sha256'],'snapshot_sha256':a['snapshot_sha256']}
            return result
        if operation=='validate_plan':
            plan=json.loads(cfg.path(a['filename']).read_text('utf-8-sig'))
            return validate(plan,cfg,self.db() if any(s.get('component_binding') for p in plan.get('pages',[]) for s in p.get('symbols',[])) else None)
        if operation=='native_net_review':
            from .net_review import validate as validate_net_review
            file=cfg.path(a['filename']);raw=file.read_bytes()
            if len(raw)>2_000_000 or hashlib.sha256(raw).hexdigest()!=a['sha256']:raise BridgeError('STALE_SOURCE','Net review specification differs from reviewed bytes or exceeds limit.')
            spec=json.loads(raw.decode('utf-8-sig'));validate_net_review(spec);source=cfg.path(spec['source'])
            if source.stat().st_size>offline.LIMIT:raise BridgeError('RESOURCE_LIMIT','Native net review accepts PRO files up to 24 MB.')
            if source.suffix.lower()!='.pro' or hashlib.sha256(source.read_bytes()).hexdigest()!=spec['source_sha256']:raise BridgeError('STALE_SOURCE','Net review source project differs from its digest.')
            sources={'project':(source,spec['source_sha256']),'spec':(file,a['sha256'])};recovery=None
            if ('resume_stage' in a)!=('resume_stage_sha256' in a):raise BridgeError('INVALID_ARGUMENT','Recovery requires a stage file and exact digest.')
            if 'resume_stage' in a:
                stage_file=cfg.path(a['resume_stage']);stage_raw=stage_file.read_bytes()
                if len(stage_raw)>100000 or hashlib.sha256(stage_raw).hexdigest()!=a['resume_stage_sha256']:raise BridgeError('STALE_SOURCE','Recovery descriptor changed.')
                recovery=json.loads(stage_raw.decode('utf-8-sig'))
                if not isinstance(recovery,dict) or set(recovery)!={'measurement-copy.pro','measurement-before-snapshot.json','measurement-active-snapshot.json'}:raise BridgeError('INVALID_PLAN','Unsupported recovery artifacts.')
                for name,item in recovery.items():
                    if not isinstance(item,dict) or set(item)!={'filename','sha256'}:raise BridgeError('INVALID_PLAN','Each recovery artifact needs a file and digest.')
                    path=cfg.path(item['filename'])
                    if path.stat().st_size>offline.LIMIT or hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:raise BridgeError('STALE_SOURCE','Recovery artifact changed or exceeds 24 MB.')
                    sources['recovery:'+name]=(path,item['sha256'])
                sources['recovery-descriptor']=(stage_file,a['resume_stage_sha256'])
            def action(context):
                request={'source':str(context.sources['project']),'spec':spec,'folder':str(context.target)}
                prepared=context.native(self.client(),'net_review_restore',{**request,'artifacts':{name:str(context.sources['recovery:'+name]) for name in recovery}}) if recovery else context.native(self.client(),'net_review_prepare',request)
                if prepared['status']!='PASS':return prepared
                return context.native(self.client(),'net_review_finish',{**request,'stage_sha256':prepared['stage_sha256']})
            return self.write_job(a['job_id'],operation,{'spec_sha256':a['sha256'],'source_sha256':spec['source_sha256'],'recovery_sha256':a.get('resume_stage_sha256')},action,sources)
        if operation=='format_reference_texts':
            from .reference_texts import validate as validate_format
            cfg.writable();file=cfg.path(a['filename']);raw=file.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=a['sha256']:raise BridgeError('STALE_SOURCE','Text positioning specification changed.')
            spec=json.loads(raw.decode('utf8'));validate_format(spec);source=cfg.path(spec['source']);snapshot=cfg.path(spec['snapshot'])
            if hashlib.sha256(source.read_bytes()).hexdigest()!=spec['source_sha256'] or hashlib.sha256(snapshot.read_bytes()).hexdigest()!=spec['snapshot_sha256']:raise BridgeError('STALE_SOURCE','Reference project or capture changed.')
            def action(context):return context.native(self.client(),'format_reference_texts',{'source':str(context.sources['project']),'snapshot':str(context.sources['snapshot']),'edits':spec['edits'],'target':str(context.target/'project.pro')})
            return self.write_job(a['job_id'],operation,{'spec_sha256':a['sha256'],'source_sha256':spec['source_sha256'],'snapshot_sha256':spec['snapshot_sha256']},action,{'plan':(file,a['sha256']),'project':(source,spec['source_sha256']),'snapshot':(snapshot,spec['snapshot_sha256'])})
        if operation in ('validate_reference','build_reference'):
            from .reference_contract import validate as validate_reference
            source=cfg.path(a['filename']);raw=source.read_bytes();spec=json.loads(raw.decode('utf-8-sig'));review=validate_reference(spec,cfg)
            if operation=='validate_reference':return review
            cfg.writable()
            if hashlib.sha256(raw).hexdigest()!=a['sha256'] or a['source_hashes']!=review['source_hashes']:raise BridgeError('STALE_SOURCE','Reference specification or its complete source digests changed.')
            sources={'__spec__':(source,a['sha256']),**{name:(cfg.path(name),h) for name,h in review['source_hashes'].items()},**{'catalog:'+key:(Path(v['path']),v['sha256']) for key,v in review.get('catalog_sources',{}).items()}}
            def action(context):
                loaded=json.loads(context.sources['__spec__'].read_text('utf8'))
                files={key:str(context.sources[loaded[key]['file']]) for key in ('audit','graphics','design','vectors')}
                if loaded.get('catalog'):files['catalog']=str(context.sources[loaded['catalog']['file']])
                files.update({'asset:'+key:str(context.sources[value['file']]) for key,value in loaded['assets'].items()})
                return context.native(self.client(),'build_reference',{'spec':loaded,'files':files,'target':str(context.target/'project.pro')})
            return self.write_job(a['job_id'],operation,{'spec_sha256':a['sha256'],'source_hashes':review['source_hashes']},action,sources)
        if operation in ('export_lists','export_pdf','clone'):
            source=cfg.path(a['filename'])
            if source.suffix.lower() not in (('.pro','.std') if operation=='clone' else ('.pro',)):raise BridgeError('FORMAT_UNSUPPORTED','PRO is required; native clone also accepts a staged V17 STD project template.')
            h=hashlib.sha256(source.read_bytes()).hexdigest()
            if a.get('sha256')!=h:raise BridgeError('STALE_SOURCE','Source digest differs from the reviewed project.')
            if operation=='export_lists':
                from .exports import write_lists
                def action(context):
                    data=context.native(self.client(),'lists',{'path':str(context.sources['project'])})
                    return write_lists(context.target,data)
            elif operation=='export_pdf':
                def action(context):
                    result=context.native(self.client(),'pdf',{'source':str(context.sources['project']),'folder':str(context.target)})
                    if a.get('compact',False):
                        from .pdf_compact import compact_native
                        result=compact_native(result,context.target)
                    return result
            else:
                def action(context):return context.native(self.client(),'clone',{'source':str(context.sources['project']),'target':str(context.target/'project.pro')})
            inputs={'source_sha256':h,'filename':str(source.relative_to(cfg.workspace))}
            if operation=='export_pdf':inputs['compact']=a.get('compact',False)
            return self.write_job(a['job_id'],operation,inputs,action,{'project':(source,h)})
        if operation=='edit_page_texts':
            from .page_text_edit import validate as validate_text_moves
            cfg.writable();file=cfg.path(a['filename']);raw=file.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=a['sha256']:raise BridgeError('STALE_SOURCE','Page-text plan changed.')
            spec=json.loads(raw.decode('utf-8-sig'))
            if not isinstance(spec,dict) or set(spec)!={'source','source_sha256','edits'}:raise BridgeError('INVALID_PLAN','Expected source, source_sha256 and exact page-text edits.')
            validate_text_moves(spec['edits']);source=cfg.path(spec['source'])
            if source.suffix.lower()!='.pro':raise BridgeError('FORMAT_UNSUPPORTED','Page-text editing requires a native PRO.')
            h=hashlib.sha256(source.read_bytes()).hexdigest()
            if h!=spec['source_sha256']:raise BridgeError('STALE_SOURCE','Page-text source PRO changed.')
            def action(context):return context.native(self.client(),'edit_page_texts',{'source':str(context.sources['project']),'edits':spec['edits'],'target':str(context.target/'project.pro')})
            return self.write_job(a['job_id'],operation,{'plan_sha256':a['sha256'],'source_sha256':h},action,{'project':(source,h),'plan':(file,a['sha256'])})
        if operation=='edit':
            cfg.writable();file=cfg.path(a['filename']);raw=file.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=a.get('sha256'):raise BridgeError('STALE_SOURCE','Edit plan differs from reviewed bytes.')
            plan=json.loads(raw.decode('utf-8-sig'))
            if not isinstance(plan,dict) or not {'source','source_sha256','edits'}<=set(plan) or set(plan)-{'source','source_sha256','edits','intent_file','intent_sha256'}:raise BridgeError('INVALID_PLAN','Expected source, source_sha256, edits and optional reviewed intent file/digest.')
            source=cfg.path(plan['source']);h=hashlib.sha256(source.read_bytes()).hexdigest()
            if h!=plan['source_sha256']:raise BridgeError('STALE_SOURCE','Source PRO changed.')
            if source.suffix.lower()!='.pro':raise BridgeError('FORMAT_UNSUPPORTED','Source PRO required.')
            edits=plan['edits']
            if not isinstance(edits,list) or not 1<=len(edits)<=1000:raise BridgeError('INVALID_PLAN','Expected 1-1000 edits.')
            import math
            for edit in edits:
                if not isinstance(edit,dict) or set(edit)-{'page','page_title','symbol','name','type','article','x_mm','y_mm','rotation','name_text'}:raise BridgeError('INVALID_PLAN','Unsupported edit field.')
                for layout_field in ('name_text',):
                    if layout_field not in edit:continue
                    from .text_layout import validate as validate_name_text
                    validate_name_text(edit[layout_field])
                    if 'symbol' not in edit:raise BridgeError('INVALID_PLAN','Name text formatting requires an explicit symbol selector.')
                if any(k in edit for k in ('type','article')):raise BridgeError('CATALOG_BINDING_REQUIRED','Free type/article edits are disabled; use a verified component binding.')
                if type(edit.get('page')) is not int or not 1<=edit['page']<=250:raise BridgeError('INVALID_PLAN','Page index must be 1-250.')
                for k,v in edit.items():
                    if k not in ('page','x_mm','y_mm','rotation','name_text','reference_text') and (not isinstance(v,str) or len(v)>200):raise BridgeError('INVALID_PLAN','Text must be at most 200 characters.')
                if 'rotation' in edit and (type(edit['rotation']) is not int or not 0<=edit['rotation']<3600):raise BridgeError('INVALID_PLAN','Rotation must be integer tenths of a degree.')
                if ('x_mm' in edit)!=('y_mm' in edit):raise BridgeError('INVALID_PLAN','Provide both x_mm and y_mm.')
                if 'x_mm' in edit and any(type(edit[k]) not in (int,float) or not math.isfinite(edit[k]) or abs(edit[k])>10000 for k in ('x_mm','y_mm')):raise BridgeError('INVALID_PLAN','Invalid edit coordinates.')
            sources={'project':(source,h),'plan':(file,a['sha256'])}
            if ('intent_file' in plan)!=('intent_sha256' in plan):raise BridgeError('INVALID_PLAN','Reviewed intent needs both file and digest.')
            if 'intent_file' in plan:
                intent_file=cfg.path(plan['intent_file']);intent_raw=intent_file.read_bytes()
                if hashlib.sha256(intent_raw).hexdigest()!=plan['intent_sha256']:raise BridgeError('STALE_SOURCE','Reviewed edit intent changed.')
                reviewed=json.loads(intent_raw.decode('utf-8-sig'));validation=validate(reviewed,cfg)
                if reviewed.get('schema')!='pcs-electrical-intent-1' or validation['semantics']['status']!='VALID':raise BridgeError('INVALID_INTENT','Edit needs an applicable, reviewed electrical intent.')
                sources['intent']=(intent_file,plan['intent_sha256'])
            def action(context):
                args={'source':str(context.sources['project']),'edits':edits,'target':str(context.target/'project.pro')}
                if 'intent' in context.sources:args['intent']=json.loads(context.sources['intent'].read_text('utf-8-sig'))
                return context.native(self.client(),'edit',args)
            return self.write_job(a['job_id'],operation,{'plan_sha256':a['sha256'],'source_sha256':h},action,sources)
        if operation=='build':
            cfg.writable();source=cfg.path(a['filename']);raw=source.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=a['sha256']:raise BridgeError('STALE_SOURCE','Plan SHA-256 differs from reviewed plan.')
            plan=json.loads(raw.decode('utf-8-sig'));v=validate(plan,cfg,self.db() if any(s.get('component_binding') for p in plan.get('pages',[]) for s in p.get('symbols',[])) else None)
            if a.get('source_hashes')!=v['source_hashes']:
                raise BridgeError('STALE_SOURCE','Symbol digests must match the reviewed validate_plan result.',details={'current_source_hashes':v['source_hashes']})
            sources={'__plan__':(source,a['sha256']),**{name:(cfg.path(name),h) for name,h in v['source_hashes'].items()},
                     **{'catalog:'+name:(Path(data['path']),data['sha256']) for name,data in v['catalog_sources'].items()}}
            def action(context):
                if v['semantics']['status']=='BLOCKED':raise BridgeError('CAPABILITY_BLOCKED','Intent requests native semantics that have not been verified.',details=v['semantics'])
                staged=json.loads(context.sources['__plan__'].read_text('utf-8-sig'))
                staging=context.target/'symbols';staging.mkdir(exist_ok=False)
                for page in staged['pages']:
                    if page.get('page_header'):
                        original=page['page_header'];digest=v['source_hashes'][original];dest=staging/(digest+'.sym')
                        if not dest.exists():dest.write_bytes(context.sources[original].read_bytes())
                        page['page_header']=str(dest.relative_to(cfg.workspace))
                    for i,s in enumerate(page.get('symbols',[])):
                        data=context.sources[s['file']].read_bytes()
                        digest=v['source_hashes'][s['file']];dest=staging/(digest+'.sym')
                        if not dest.exists():dest.write_bytes(data)
                        s['file']=str(dest.relative_to(cfg.workspace))
                for connection in staged.get('connections',[]):
                    if connection.get('via_reference'):
                        reference=connection['via_reference'];original=reference['file'];digest=v['source_hashes'][original]
                        dest=staging/(digest+'.sym')
                        if not dest.exists():dest.write_bytes(context.sources[original].read_bytes())
                        reference['file']=str(dest.relative_to(cfg.workspace))
                result=context.native(self.client(),'build',{'plan':staged,'target':str(context.target/'project.pro')})
                if result.get('capture_scope')=='single-open-document' and 'native_lists' in result:
                    # Export exactly the fresh native lists used for this build's
                    # reopened topology proof, before discarding that evidence.
                    if hashlib.sha256((context.target/'project.pro').read_bytes()).hexdigest()!=result['sha256']:
                        raise BridgeError('STALE_SOURCE','New native project changed before its captured lists were written.')
                    from .exports import write_lists
                    folder=context.target/'lists';folder.mkdir(exist_ok=False)
                    data={'lists':result['native_lists'],'tier':'native-generated-lists','file':str(context.target/'project.pro'),
                          'source_sha256':result['sha256'],'capture_scope':'single-open-document','source':'fresh-reopened-build-capture'}
                    result['list_exports']=write_lists(folder,data)
                result['component_coverage']=v['component_coverage']
                result['layout_preflight']=v['layout_preflight']
                return result
            return self.write_job(a['job_id'],operation,{'plan_sha256':a['sha256'],'source_hashes':v['source_hashes']},action,sources)
        if operation=='job':
            from .jobs import Jobs
            return Jobs(cfg).get(a['job_id'])
        raise BridgeError('UNKNOWN_OPERATION','Operation is not in the public allowlist.')
