"""Invoke our original module via the documented V17 ExecuteModule entry.

No COM registration, vendor binary patch, MIF/menu install or arbitrary script.
Only a nonce/PID/document-bound fixed report update is exposed.
"""
import configparser,hashlib,json,shutil,struct,tempfile,uuid
from pathlib import Path
from .config import local_path
from .errors import BridgeError

ROOT=Path(__file__).resolve().parents[1]/'native-module'

def verified_binary():
    manifest=json.loads((ROOT/'module.json').read_text('utf8'))
    if manifest.get('schema')!='engiaxis-v17-module-1' or manifest.get('binary')!='prebuilt/EngiAxisV17Reports.dll' or manifest.get('source')!='EngiAxisV17Reports.lpr':raise BridgeError('NATIVE_MODULE_CHANGED','Unexpected original native module manifest.')
    source=ROOT/manifest['source'];binary=ROOT/manifest['binary'];raw=binary.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=manifest['sha256'] or hashlib.sha256(source.read_bytes()).hexdigest()!=manifest['source_sha256']:raise BridgeError('NATIVE_MODULE_CHANGED','Original module/source differs from the reviewed build.')
    pe=struct.unpack_from('<I',raw,60)[0]
    if raw[:2]!=b'MZ' or raw[pe:pe+4]!=b'PE\0\0' or struct.unpack_from('<H',raw,pe+4)[0]!=0x14c:raise BridgeError('NATIVE_MODULE_CHANGED','Expected the original Win32 V17 module.')
    return binary,manifest

def ini(path,sections):
    parser=configparser.ConfigParser(interpolation=None);parser.read_dict(sections)
    with path.open('w',encoding='utf16',newline='') as stream:parser.write(stream)

def update(adapter,doc,functions,folder):
    adapter._assert_owned();adapter._verify_document(doc,Path(doc.FullName))
    if adapter.cfg.expected_major!=17 or any(type(f) is not int or f not in (3,4,6,7,8,9) for f in functions) or not 1<=len(functions)<=6:raise BridgeError('INVALID_ARGUMENT','Native module accepts only 1-6 declared V17 report functions.')
    from .discovery import selected
    if selected(adapter.cfg)['bits']!=32:raise BridgeError('VERSION_UNSUPPORTED','The original V17 report module requires the selected x86 vendor process.')
    binary,manifest=verified_binary();module=local_path(adapter.cfg.executable.parent/('EngiAxisV17Reports_'+manifest['sha256'][:16]+'.dll'))
    if module.exists() and hashlib.sha256(module.read_bytes()).hexdigest()!=manifest['sha256']:raise BridgeError('PRIVATE_INSTALLATION_CHANGED','Versioned original module cache differs; no overwrite performed.')
    if not module.exists():shutil.copyfile(binary,module)
    from .environment import pdf_scratch_parent
    parent,_=pdf_scratch_parent(adapter.cfg.runtime);scratch=local_path(Path(tempfile.mkdtemp(prefix='pcschematic-module-',dir=parent)),exists=True)
    nonce=uuid.uuid4().hex;pid=adapter.process.pid;fullname=str(doc.FullName)
    request=scratch/'request.ini';owner=scratch/'owner.ini';receipt=scratch/'result.ini'
    ini(request,{'request':{'nonce':nonce,'pid':str(pid),'document':fullname,'functions':','.join(str(x) for x in functions)}})
    ini(owner,{'owner':{'nonce':nonce,'pid':str(pid),'purpose':'engiaxis-v17-owned-report-module'}});ini(receipt,{'result':{'status':'NOT RUN'}})
    record={'module_sha256':manifest['sha256'],'source_sha256':manifest['source_sha256'],'pid':pid,'document':fullname,'functions':functions,'nonce':nonce,'scratch':str(scratch),'route':'V17 documented ExecuteModule with original in-process DLL; no registration'}
    stage=adapter.cfg.runtime/'native-module-stages';stage.mkdir(exist_ok=True);stage_file=stage/(nonce+'.json');stage_file.write_text(json.dumps(record,ensure_ascii=False,indent=2),'utf8')
    try:
        parameters='EARequest='+str(request)+';UIInteractive=FALSE;'
        if not parameters.isascii() or len(parameters)>240:raise BridgeError('BATCH_PATH_UNSUPPORTED','Legacy V17 module request must fit its ASCII parameter contract.')
        doc.Activate();adapter._verify_document(doc,Path(fullname))
        adapter.app.ExecuteModule(str(module),parameters)
        adapter._assert_owned();adapter._verify_document(doc,Path(fullname))
        result=configparser.ConfigParser(interpolation=None);result.read(receipt,encoding='utf16');values=dict(result['result']);record['receipt']=values
        (folder/'native-report-module-receipt.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),'utf8')
        if values.get('nonce')!=nonce or values.get('pid')!=str(pid) or values.get('document','').casefold()!=fullname.casefold():raise BridgeError('NATIVE_MODULE_HANDSHAKE','V17 module did not return the exact owned nonce/PID/document.',details={'receipt':values})
        if values.get('status')!='PASS' or values.get('calls')!=str(len(functions)):raise BridgeError('NATIVE_REPORT_FAILED','The native in-process report update did not pass.',details={'receipt':values})
        return record
    finally:
        stage_file.write_text(json.dumps(record,ensure_ascii=False,indent=2),'utf8')
        # Remove only our three named files; unexpected contents are preserved.
        for file in (request,owner,receipt):
            file=local_path(file,exists=True)
            if file.parent!=scratch or file.stat().st_nlink!=1:raise BridgeError('PATH_REFUSED','Native module scratch identity changed; cleanup refused.')
            file.unlink()
        try:scratch.rmdir()
        except OSError:record['scratch_cleanup']='Unexpected contents preserved.'
