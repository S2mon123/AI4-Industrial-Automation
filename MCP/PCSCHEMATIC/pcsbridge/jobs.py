"""Single write protocol shared by every authoring/export operation."""
import hashlib,json,os,re,shutil,uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from . import __version__
from .config import local_path
from .errors import BridgeError

SCHEMA='pcs-write-job-1'

def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)

def identifier(key):
    if not isinstance(key,str) or not re.fullmatch('[a-zA-Z0-9_-]{1,64}',key):raise BridgeError('INVALID_ARGUMENT','Invalid job_id.')
    return key

def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def outcome(result):
    observed=[]
    def walk(value):
        if isinstance(value,dict):
            for key,val in value.items():
                if key in ('status','state') and isinstance(val,str) and val in ('FAIL','BLOCKED','PARTIAL','UNKNOWN'):observed.append(val)
                elif isinstance(val,(dict,list)):walk(val)
        elif isinstance(value,list):
            for val in value:walk(val)
    walk(result)
    return next((s for s in ('UNKNOWN','FAIL','BLOCKED','PARTIAL') if s in observed),'PASS')

@contextmanager
def lock(path):
    path=local_path(path)
    f=path.open('a+b')
    if path.stat().st_size==0:f.write(b'0');f.flush()
    f.seek(0)
    try:
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError as e:
        f.close();raise BridgeError('BUSY','Job is owned by another active writer.',retryable=True) from e
    try:yield
    finally:
        f.seek(0)
        if os.name=='nt':msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:fcntl.flock(f.fileno(),fcntl.LOCK_UN)
        f.close()

@dataclass
class Context:
    target:Path
    sources:dict
    native_started:bool=False
    def native(self,client,operation,args):
        self.native_started=True
        return client.call(operation,args)

class Jobs:
    def __init__(self,cfg):
        self.cfg=cfg;self.root=local_path(cfg.runtime/'jobs');self.root.mkdir(exist_ok=True,parents=True)
    def save(self,path,entry):
        temp=path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
        temp.write_text(json.dumps(entry,ensure_ascii=False,indent=2,allow_nan=False),'utf8');temp.replace(path)
    def get(self,key):
        key=identifier(key);path=local_path(self.root/(key+'.json'),exists=True)
        entry=json.loads(path.read_text('utf8'))
        if entry.get('schema')==SCHEMA and entry.get('state')=='RUNNING':
            try:
                with lock(self.root/(key+'.lock')):
                    entry=json.loads(path.read_text('utf8'))
                    if entry['state']=='RUNNING':
                        entry.update(state='UNKNOWN',error={'code':'OWNER_EXITED','message':'Writer no longer owns its job lock; native execution outcome is unknown.'})
                        self.save(path,entry)
            except BridgeError as e:
                if e.code!='BUSY':raise
                entry['active_writer']=True
        return entry
    def run(self,key,operation,inputs,action,source_paths=None):
        cfg=self.cfg;cfg.writable();key=identifier(key)
        # Every input path and expected digest is part of the operation-bound identity.
        sources={}
        for label,spec in (source_paths or {}).items():
            path,expected=spec;path=local_path(path,exists=True)
            if not path.is_file():raise BridgeError('PATH_REFUSED','Job inputs must be regular files.')
            sources[label]={'path':str(path),'sha256':expected}
        adapter={'major':cfg.expected_major,'executable':str(cfg.executable) if cfg.executable else None}
        if cfg.executable:
            adapter['executable_sha256']=digest(local_path(cfg.executable,exists=True))
            library=cfg.executable.with_suffix('.tlb')
            if library.is_file():adapter['typelib_sha256']=digest(local_path(library,exists=True))
        from .runtime_identity import capture
        reviewed={'schema':SCHEMA,'operation':operation,'workspace':str(cfg.workspace.resolve()),'version':__version__,
                  'runtime_source_sha256':capture()['source_sha256'],'adapter':adapter,'inputs':inputs,'sources':sources}
        fingerprint=hashlib.sha256(canonical(reviewed).encode('utf8')).hexdigest()
        receipt=self.root/(key+'.json')
        with lock(self.root/(key+'.lock')):
            if receipt.exists():
                old=json.loads(receipt.read_text('utf8'))
                if old.get('schema')!=SCHEMA or old.get('operation')!=operation or old.get('fingerprint')!=fingerprint:
                    raise BridgeError('JOB_CONFLICT','job_id is permanently bound to another operation or complete input set.')
                if old['state']=='RUNNING':
                    old.update(state='UNKNOWN',error={'code':'OWNER_EXITED','message':'Previous writer exited without a terminal receipt.'});self.save(receipt,old)
                return old
            target=cfg.path('outputs/'+key,must_exist=False,write=True)
            if target.exists():raise BridgeError('EXISTS','Output directory already exists; only a fresh directory may be claimed.')
            entry={**reviewed,'job_id':key,'fingerprint':fingerprint,'state':'RUNNING','target':str(target),'owner_pid':os.getpid()}
            self.save(receipt,entry)
            context=Context(target,{})
            try:
                required=sum(Path(s['path']).stat().st_size for s in sources.values())+16_000_000
                if shutil.disk_usage(cfg.runtime).free<required:raise BridgeError('DISK_SPACE','Insufficient free space for job-owned input snapshots.')
                staging=local_path(cfg.runtime/'job-inputs'/key);staging.mkdir(parents=True,exist_ok=False)
                for index,(label,spec) in enumerate(sources.items()):
                    source=Path(spec['path']);expected=spec['sha256']
                    if digest(source)!=expected:raise BridgeError('STALE_SOURCE','Input changed before snapshot.',details={'input':label})
                    snapshot=staging/(str(index)+source.suffix)
                    shutil.copy2(source,snapshot)
                    if digest(snapshot)!=expected or digest(source)!=expected:raise BridgeError('STALE_SOURCE','Input changed while creating snapshot.',details={'input':label})
                    snapshot.chmod(0o444)
                    context.sources[label]=snapshot
                target.mkdir(parents=True,exist_ok=False)
                result=action(context)
                canonical(result) # Reject non-finite/unserializable results before claiming success.
                entry.update(state=outcome(result),result=result)
                changed=[label for label,spec in sources.items() if digest(Path(spec['path']))!=spec['sha256']]
                entry['source_postcheck']={'unchanged':not changed,'changed_inputs':changed}
                if changed:entry.update(state='FAIL',error={'code':'SOURCE_CHANGED_DURING_JOB','message':'An original input differs from its reviewed digest; no source-preservation claim is made.','inputs':changed})
            except BridgeError as e:
                entry.update(state='UNKNOWN' if e.code in ('TIMEOUT_UNKNOWN','WORKER_EXITED','DISCONNECTED') else 'BLOCKED' if e.code in ('PDF_EXPORT_BLOCKED','VERSION_UNVERIFIED','CAPABILITY_BLOCKED') else 'FAIL',error=e.as_dict())
            except Exception as e:
                entry.update(state='UNKNOWN' if context.native_started else 'FAIL',error={'code':'JOB_EXCEPTION','message':str(e),'type':type(e).__name__})
            self.save(receipt,entry)
            return entry
