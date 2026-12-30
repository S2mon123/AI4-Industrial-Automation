"""Discover/stage only resources from the explicitly selected V17 installation."""
import hashlib,re
from pathlib import Path
from .discovery import selected
from .config import local_path
from .errors import BridgeError

KINDS={'page_headers':('SYMBOL/HEAD','.sym'),'chinese_headers':('SYMBOL/MISC_CN','.sym'),'plc_symbols':('SYMBOL/PLC346','.sym'),'page_templates':('STANDARD/Template','.std'),'electrical_symbols':('SYMBOL/EN60617','.sym'),'auxiliary_symbols':('SYMBOL/MISC','.sym')}
KINDS.update(pneumatic_symbols=('SYMBOL/IECPNEU','.sym'),mechanical_symbols=('SYMBOL/MECTYPE','.sym'))

def resources(cfg,kind):
    if cfg.expected_major!=17:raise BridgeError('VERSION_UNVERIFIED','This resource contract only accepts selected V17.')
    evidence=selected(cfg)
    if evidence['major']!=17:raise BridgeError('VERSION_MISMATCH','Selected resource installation is not V17.')
    if kind not in KINDS:raise BridgeError('INVALID_ARGUMENT','Unknown V17 resource category.')
    sub,extension=KINDS[kind];base=cfg.executable.parent;folder=local_path(base/sub,exists=True);files=[]
    for file in sorted(folder.rglob('*')):
        if not file.is_file() or file.suffix.lower()!=extension:continue
        file=local_path(file,exists=True)
        if folder not in file.parents:raise BridgeError('PATH_REFUSED','Resource escaped selected installation.')
        if file.stat().st_size>4_000_000:continue
        files.append(file)
        if len(files)>20000:raise BridgeError('RESOURCE_LIMIT','Selected V17 resource inventory exceeds limit.')
    return evidence,base,files

def describe(base,file,kind):
    raw=file.read_bytes();match=re.search(rb'\bV(\d+\.\d+)\b',raw[:2048]);version=match[1].decode('ascii') if match else None
    return {'relative':str(file.relative_to(base)).replace('\\','/'),'kind':kind,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'stored_format_version':version,'provenance':'File shipped in the selected V17 installation; older stored symbol/template format versions do not change the selected V17 runtime baseline.','native_load_verified':False}

def inventory(cfg,kind,start=0,limit=50):
    if type(start) is not int or start<0 or type(limit) is not int or not 1<=limit<=200:raise BridgeError('INVALID_ARGUMENT','Resource range is invalid.')
    evidence,base,files=resources(cfg,kind)
    return {'installation':evidence,'total':len(files),'items':[describe(base,p,kind) for p in files[start:start+limit]],'tier':'selected-V17-installation-file-discovery'}

def choose(cfg,kind,relative,digest):
    if not isinstance(relative,str) or ':' in relative or '..' in Path(relative).parts or Path(relative).is_absolute():raise BridgeError('PATH_REFUSED','Resource must be selected by installation-relative path.')
    evidence,base,files=resources(cfg,kind);matches=[f for f in files if str(f.relative_to(base)).replace('\\','/').casefold()==relative.replace('\\','/').casefold()]
    if len(matches)!=1:raise BridgeError('RESOURCE_NOT_UNIQUE','Resource does not match one file in the selected V17 category.')
    item=describe(base,matches[0],kind)
    if item['sha256']!=digest:raise BridgeError('STALE_SOURCE','Selected V17 resource bytes changed.')
    return matches[0],item,evidence
