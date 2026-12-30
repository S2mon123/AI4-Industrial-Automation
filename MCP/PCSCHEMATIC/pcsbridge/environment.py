"""Build a child-only environment consistent with the selected vendor PE architecture."""
import os

def isolate_worker_temp(runtime):
    """Reset a Python temp cache inherited from site initialization, in this worker only."""
    import tempfile
    from .config import local_path
    from .errors import BridgeError
    target=local_path(runtime/'vendor-temp');target.mkdir(parents=True,exist_ok=True)
    os.environ['TEMP']=str(target);os.environ['TMP']=str(target);tempfile.tempdir=str(target)
    resolved=local_path(tempfile.gettempdir(),exists=True)
    if resolved!=target:raise BridgeError('RUNTIME_TEMP_NOT_ISOLATED','Private worker temporary directory differs from its owned runtime.')
    return {'pid':os.getpid(),'TEMP':os.environ['TEMP'],'TMP':os.environ['TMP'],'python_temp_directory':str(resolved),'isolated':True}

def pdf_scratch_parent(runtime):
    """V17 batch paths need ASCII/no spaces; use an owned child on the task volume."""
    from pathlib import Path
    from .config import local_path
    from .errors import BridgeError
    supplied=os.environ.get('PCSCHEMATIC_BATCH_SCRATCH')
    if supplied:
        parent=local_path(supplied,exists=True);policy='explicit-configuration'
    elif str(runtime).isascii() and not any(c.isspace() for c in str(runtime)):
        parent=local_path(runtime,exists=True);policy='private-runtime'
    else:
        parent=local_path(Path(runtime.anchor),exists=True);policy='task-volume-ascii-fallback'
    if not parent.is_dir() or not str(parent).isascii() or any(c.isspace() for c in str(parent)):
        raise BridgeError('BATCH_PATH_UNSUPPORTED','PDF scratch parent must be an existing ASCII local directory without spaces.')
    return parent,policy

def vendor_environment(bits,runtime=None):
    env=os.environ.copy()
    if runtime is not None:
        from .config import local_path
        temp=local_path(runtime/'vendor-temp');temp.mkdir(parents=True,exist_ok=True)
        for name in list(env):
            if name.casefold() in ('temp','tmp'):del env[name]
        env['TEMP']=str(temp);env['TMP']=str(temp)
    if os.name=='nt' and bits==32:
        import winreg
        # A 64-bit host can pass its CommonProgramFiles to a 32-bit child. OLE DB uses
        # that value to locate resources/providers, so a valid DLL can fail in its factory.
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\Microsoft\Windows\CurrentVersion',0,winreg.KEY_READ|winreg.KEY_WOW64_32KEY) as k:
            program=winreg.QueryValueEx(k,'ProgramFilesDir')[0]
            common=winreg.QueryValueEx(k,'CommonFilesDir')[0]
        for name in list(env):
            if name.casefold() in ('programfiles','commonprogramfiles'):del env[name]
        env['ProgramFiles']=program
        env['CommonProgramFiles']=common
    return env
