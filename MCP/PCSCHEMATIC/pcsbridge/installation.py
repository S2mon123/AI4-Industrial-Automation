"""Ownership check for an isolated, unchanged vendor executable copy."""
import configparser,hashlib,json
from pathlib import Path
from .config import local_path
from .errors import BridgeError

MARKER='.engiaxis-private-installation.json'

def check(cfg,evidence):
    root=cfg.executable.parent.resolve();marker=local_path(root/MARKER,exists=True)
    data=json.loads(marker.read_text('utf-8-sig'))
    if data.get('schema')!='pcs-private-installation-1' or data.get('purpose')!='task-owned-vendor-copy':
        raise BridgeError('PRIVATE_INSTALLATION_REQUIRED','Native launch requires an owned vendor installation copy.')
    source=Path(data.get('source_executable',''))
    if not source.is_absolute() or source.resolve()==cfg.executable.resolve():raise BridgeError('PRIVATE_INSTALLATION_REQUIRED','Original installation and private copy must be different paths.')
    if data.get('executable_sha256')!=evidence['sha256']:raise BridgeError('PRIVATE_INSTALLATION_CHANGED','Private vendor executable differs from its creation record.')
    with Path(evidence['typelib']).open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    if data.get('typelib_sha256')!=digest:raise BridgeError('PRIVATE_INSTALLATION_CHANGED','Private type library differs from its creation record.')
    ini=local_path(root/'PCSCAD.INI',exists=True);raw=ini.read_bytes()
    settings=configparser.ConfigParser(interpolation=None,strict=False);settings.read_string(raw.decode('utf16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'))
    cache=next((value for section in settings.values() for key,value in section.items() if key.casefold()=='cachedirectory'),None)
    if cache is None:raise BridgeError('PRIVATE_CACHE_REQUIRED','Private vendor copy must explicitly configure CacheDirectory.')
    cache_path=local_path(cache.replace('%SYSDIR%',str(root)+'\\').replace('%sysdir%',str(root)+'\\'),exists=True)
    if root not in cache_path.parents or not cache_path.is_dir():raise BridgeError('PRIVATE_CACHE_REQUIRED','Vendor symbol cache must be a directory inside this owned installation copy.')
    return {'private_installation':str(root),'source_executable':str(source),'executable_unchanged':True,'typelib_unchanged':True,'cache_directory':str(cache_path),'private_cache_verified':True}
