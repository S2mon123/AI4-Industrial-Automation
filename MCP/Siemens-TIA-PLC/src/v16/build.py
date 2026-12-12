"""Build the V16-only native host against an explicitly selected, local Siemens API."""
import argparse,hashlib,json,os,subprocess
from pathlib import Path
from xml.sax.saxutils import escape

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',type=Path,required=True);a=p.parse_args()
    settings=json.loads(a.config.read_text(encoding='utf-8'))
    api=Path(settings['api_dir'])/'Siemens.Engineering.dll'
    if not api.is_file():raise FileNotFoundError('V16 Siemens.Engineering.dll is required')
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    target=Path(settings['native_host']);target.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run([str(csc),'/nologo','/target:exe','/platform:x64','/optimize+','/debug-','/utf8output',
      '/out:'+str(target),'/reference:'+str(api),'/reference:'+str(api.with_name('Siemens.Engineering.Hmi.dll')),'/reference:System.Core.dll',
      '/reference:System.Web.Extensions.dll','/reference:System.Xml.Linq.dll',
      str(Path(__file__).with_name('NativeHost.cs')),str(Path(__file__).with_name('HmiActions.cs'))],check=True)
    # ConfigurationManager rejects arbitrary root attributes. Write a default
    # asm.v1 namespace locally instead of an xmlns:prefix on configuration.
    config='''<?xml version="1.0" encoding="utf-8"?>
<configuration><startup><supportedRuntime version="v4.0" sku=".NETFramework,Version=v4.8"/></startup>
<runtime><assemblyBinding xmlns="urn:schemas-microsoft-com:asm.v1"><dependentAssembly>
<assemblyIdentity name="Siemens.Engineering" publicKeyToken="d29ec89bac048f84" culture="neutral"/>
<codeBase version="16.0.0.0" href="'''+escape(api.resolve().as_uri(),{'"':'&quot;'})+'''"/>
</dependentAssembly><dependentAssembly><assemblyIdentity name="Siemens.Engineering.Hmi" publicKeyToken="d29ec89bac048f84" culture="neutral"/>
<codeBase version="16.0.0.0" href="'''+escape(api.with_name('Siemens.Engineering.Hmi.dll').resolve().as_uri(),{'"':'&quot;'})+'''"/>
</dependentAssembly></assemblyBinding></runtime></configuration>'''
    Path(str(target)+'.config').write_text(config,encoding='utf-8')
    result={'native_host_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),
      'api_sha256':hashlib.sha256(api.read_bytes()).hexdigest(),'native_build':'passed',
      'vendor_DLL_copied':False,'TIA_project_creation_verified':False}
    (target.parent/'build-result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))
if __name__=='__main__':main()
