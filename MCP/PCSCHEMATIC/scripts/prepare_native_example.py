"""Copy vendor examples into a fresh workspace input subdirectory; never alter an installation."""
import argparse,hashlib,json,shutil,sys,uuid
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from pcsbridge.config import Config
from pcsbridge.discovery import selected
p=argparse.ArgumentParser();p.add_argument('--config',required=True);a=p.parse_args();cfg=Config.load(a.config)
evidence=selected(cfg);install=cfg.executable.parent
name='native-example-'+uuid.uuid4().hex[:8];destination=cfg.workspace/'inputs'/name
destination.mkdir(parents=True,exist_ok=False)
sources={'P_TERM.SYM':install/'SYMBOL/MISC/P_TERM.SYM','motor.pro':install/'PROJECT/PCSMOTORDEMO1.pro'}
provenance={}
for name_,source in sources.items():
    if not source.is_file():raise SystemExit('Required vendor example not found: '+str(source))
    shutil.copy2(source,destination/name_)
    provenance[name_]={'source':str(source),'sha256':hashlib.sha256(source.read_bytes()).hexdigest()}
file=str((destination/'P_TERM.SYM').relative_to(cfg.workspace))
plan={'schema':'pcs-electrical-intent-1','title':'EngiAxis native V17 terminal acceptance',
      'devices':[{'id':'device1','tag':'-X1'},{'id':'device2','tag':'-X2'}],
      'pages':[{'id':'page1','number':'1','title':'Native terminal connection',
      'symbols':[{'id':'x1','device_id':'device1','file':file,'name':'-X1','x_mm':50,'y_mm':100,'pins':[{'id':'out','index':3,'expected_name':'0','required':True}]},
                 {'id':'x2','device_id':'device2','file':file,'name':'-X2','x_mm':50,'y_mm':50,'pins':[{'id':'in','index':4,'expected_name':'0','required':True}]}]}],
      'nets':[{'id':'wire-net'}],'connections':[{'id':'wire1','net_id':'wire-net','from':{'symbol_id':'x1','pin_id':'out'},'to':{'symbol_id':'x2','pin_id':'in'}}]}
target=cfg.workspace/'plans'/f'{name}.json';target.parent.mkdir(exist_ok=True);target.write_text(json.dumps(plan,ensure_ascii=False,indent=2),'utf8')
(destination/'provenance.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2),'utf8')
print(json.dumps({'plan':str(target),'vendor_template':str(destination/'motor.pro'),'provenance':provenance,'next':'validate_plan, review hashes, then build with a new job_id. Verify actual pin coordinates via native_library/native_inspect.'},ensure_ascii=False,indent=2))
