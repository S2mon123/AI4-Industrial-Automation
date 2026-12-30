"""Read-only, bounded installation discovery; never modifies COM registration."""
import hashlib
import os
import platform
import re
import struct
from pathlib import Path
from .errors import BridgeError
from .config import local_path

PROGID='PCsELautomation.Application'  # Vendor HowToGetConnected.html

def file_evidence(filename):
    p=local_path(filename, exists=True)
    import win32api
    v=win32api.GetFileVersionInfo(str(p),'\\')
    version=[v['FileVersionMS']>>16,v['FileVersionMS']&65535,v['FileVersionLS']>>16,v['FileVersionLS']&65535]
    with p.open('rb') as f:
        head=f.read(64)
        if head[:2]!=b'MZ': raise BridgeError('INVALID_EXECUTABLE','Not a Windows PE file.')
        f.seek(struct.unpack_from('<I',head,60)[0]);pe=f.read(6)
    if pe[:4]!=b'PE\0\0': raise BridgeError('INVALID_EXECUTABLE','Invalid PE signature.')
    with p.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    return {'path':str(p),'version':'.'.join(map(str,version)),'major':version[0],
            'machine':hex(struct.unpack_from('<H',pe,4)[0]),
            'bits':32 if pe[4:6]==b'\x4c\x01' else 64,
            'sha256':digest,
            'typelib':str(p.with_suffix('.tlb')) if p.with_suffix('.tlb').is_file() else None}

def registration():
    import winreg
    rows=[]
    for view in (winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY):
        row={'view':32 if view==winreg.KEY_WOW64_32KEY else 64}
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,PROGID+'\\CLSID',0,winreg.KEY_READ|view) as k:
                row['clsid']=winreg.QueryValue(k,None)
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,'CLSID\\'+row['clsid']+'\\LocalServer32',0,winreg.KEY_READ|view) as k:
                row['command']=winreg.QueryValue(k,None)
                match=re.match(r'^"([^"]+)"|^(.+?\.exe)(?:\s|$)',row['command'],re.I)
                if match:
                    row['executable']=match.group(1) or match.group(2)
                    row['exists']=Path(row['executable']).is_file()
        except OSError as e:row['winerror']=e.winerror
        rows.append(row)
    return rows

def discover(cfg):
    if os.name!='nt':return {'platform':platform.platform(),'candidates':[],'registration':[],'status':'BLOCKED'}
    regs=registration()
    candidates=[]
    if cfg.executable:candidates.append(cfg.executable)
    for r in regs:
        if r.get('exists'):candidates.append(Path(r['executable']))
    roots=list(cfg.roots)
    for env in ('ProgramFiles','ProgramFiles(x86)','ProgramData'):
        parent=Path(os.environ.get(env,os.devnull))
        if parent.is_dir():
            roots.extend(p for p in parent.iterdir() if p.is_dir() and 'pcschematic' in p.name.casefold())
    for root in roots:
        for parent in [root,*[p for p in root.iterdir() if p.is_dir()][:40]]:
            for name in ('PCsELcad.exe',):
                if (parent/name).is_file():candidates.append(parent/name)
    seen=set();rows=[]
    for p in candidates:
        if str(p).casefold() in seen:continue
        seen.add(str(p).casefold())
        try:rows.append(file_evidence(p))
        except Exception as e:rows.append({'path':str(p),'error':str(e)})
    return {'platform':platform.platform(),'python_bits':struct.calcsize('P')*8,'registration':regs,
            'expected_major':cfg.expected_major,'candidates':rows,
            'status':'PASS' if any(r.get('major')==cfg.expected_major for r in rows) else 'BLOCKED',
            'native_session':False,'tier':'file-and-registry-discovery'}

def selected(cfg):
    if not cfg.executable:raise BridgeError('EXECUTABLE_REQUIRED','Select an explicit discovered executable before native connection.')
    e=file_evidence(cfg.executable)
    if e['major']!=cfg.expected_major:
        raise BridgeError('VERSION_MISMATCH','Executable major differs from selected adapter.',details=e)
    if not e['typelib']:raise BridgeError('TYPELIB_MISSING','An adjacent vendor type library is required.')
    # Explicitly reject common altered-binary staging locations. No vendor binary is changed.
    if any(x.casefold() in ('patched','crack','keygen') for x in cfg.executable.parts):
        raise BridgeError('UNSUPPORTED_BINARY','Select the original installed vendor executable.')
    return e
