import argparse
import json
import sys
from pcsbridge.service import Service

def main():
    # A machine-readable CLI always emits UTF-8, including redirected Windows
    # streams whose inherited code page cannot encode native paths or labels.
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description='PCSCHEMATIC isolated CLI / MCP shared core')
    parser.add_argument('--config');parser.add_argument('operation');parser.add_argument('--args',default='{}',help='JSON object')
    parser.add_argument('--args-file',help='UTF-8 JSON object file')
    ns=parser.parse_args();service=Service(ns.config)
    try:
        args=json.loads(open(ns.args_file,encoding='utf-8-sig').read() if ns.args_file else ns.args)
        result=service.call(ns.operation,**args)
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0 if result['ok'] else 2
    finally:service.close()
if __name__=='__main__':sys.exit(main())
