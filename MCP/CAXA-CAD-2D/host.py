"""Local installation discovery. Never starts or attaches to the host."""
import os
from pathlib import Path

def discover():
    if os.name!='nt':return {'status':'WINDOWS_REQUIRED'}
    import winreg,win32api
    root=os.getenv('CAXA_INSTALL_ROOT')
    paths=[]
    if root:
        paths=[Path(root)/'Bin64'/'CDRAFT_M.exe']
    else:
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,r'CaxaDraft.Document\CLSID') as k:
                clsid=winreg.QueryValue(k,None)
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,'CLSID\\'+clsid+'\\LocalServer32') as k:
                paths.append(Path(winreg.QueryValue(k,None).strip('" ')))
        except OSError:pass
        for view in (winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',0,winreg.KEY_READ|view) as key:
                    for index in range(winreg.QueryInfoKey(key)[0]):
                        try:
                            with winreg.OpenKey(key,winreg.EnumKey(key,index)) as app:
                                if '电子图板' in winreg.QueryValueEx(app,'DisplayName')[0]:
                                    paths.append(Path(winreg.QueryValueEx(app,'InstallLocation')[0])/'Bin64'/'CDRAFT_M.exe')
                        except OSError:continue
            except OSError:pass
    found=[]
    for p in dict.fromkeys(paths):
        if not p.is_absolute() or str(p).startswith('\\\\') or p.name.lower()!='cdraft_m.exe' or not p.is_file():continue
        try:
            info=win32api.GetFileVersionInfo(str(p),'\\')
            a,b=info['FileVersionMS'],info['FileVersionLS']
            version=f'{a>>16}.{a&65535}.{b>>16}.{b&65535}'
            found.append(dict(exe=str(p),version=version))
        except Exception:continue
    if len(found)!=1:return dict(status='SELECT_INSTALL' if found else 'NOT_FOUND',candidates=found)
    return dict(status='DETECTED' if found[0]['version']=='24.0.0.17670' else 'UNTESTED_BUILD',**found[0])
