"""Rebuild the original V17 x86 module in a new directory; no installation."""
import argparse,hashlib,json,os,struct,subprocess
from pathlib import Path

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--compiler',required=True);parser.add_argument('--units-root',required=True);parser.add_argument('--output',required=True);args=parser.parse_args()
    root=Path(__file__).resolve().parents[1];compiler=Path(args.compiler).resolve();units=Path(args.units_root).resolve();out=Path(args.output).resolve()
    if not compiler.is_file() or not units.is_dir() or out.exists():raise SystemExit('Existing compiler/units and a new output directory are required. No packaged binary is overwritten.')
    out.mkdir(parents=True,exist_ok=False);(out/'units').mkdir();source=root/'native-module/EngiAxisV17Reports.lpr'
    command=[str(compiler),'-n','-Mdelphi','-Twin32','-O2','-Xs','-Fu'+str(units/'*'),'-Fl'+str(compiler.parent),'-FU'+str(out/'units'),'-FE'+str(out),str(source)]
    env={**os.environ,'TEMP':str(out),'TMP':str(out)}
    proc=subprocess.run(command,cwd=root,env=env,capture_output=True,timeout=120)
    (out/'compiler-stdout.txt').write_bytes(proc.stdout);(out/'compiler-stderr.txt').write_bytes(proc.stderr)
    if proc.returncode:raise SystemExit('Compiler failed; inspect the preserved output. Exit '+str(proc.returncode))
    binary=out/'EngiAxisV17Reports.dll';raw=binary.read_bytes();pe=struct.unpack_from('<I',raw,60)[0]
    if raw[:2]!=b'MZ' or raw[pe:pe+4]!=b'PE\0\0' or struct.unpack_from('<H',raw,pe+4)[0]!=0x14c:raise SystemExit('Compiler did not produce a Win32 module.')
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    result={'status':'PASS','compiler_exit':proc.returncode,'compiler_sha256':digest(compiler),'source_sha256':digest(source),'binary_sha256':digest(binary),'bytes':len(raw),'arguments':command,'scope':'Build only; no registration, PATH, CAD, shared configuration or packaged-binary changes.'}
    (out/'build-receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8');print(json.dumps(result,ensure_ascii=True))

if __name__=='__main__':main()
