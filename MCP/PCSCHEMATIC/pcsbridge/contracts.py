"""One argument contract for MCP and CLI; no ignored extra operation arguments."""
import json
from pathlib import Path
from .errors import BridgeError

PATH=Path(__file__).resolve().parents[1]/'docs/TOOLS.json'

def validate_request(operation,arguments):
    contracts=json.loads(PATH.read_text('utf8'))['operations']
    if operation not in contracts:raise BridgeError('UNKNOWN_OPERATION','Operation is not in the public allowlist.')
    contract=contracts[operation];required=set(contract.get('required',[]));optional=set(contract.get('optional',{}))
    missing=required-set(arguments);extra=set(arguments)-required-optional
    if missing or extra:raise BridgeError('INVALID_ARGUMENT','Arguments differ from the operation contract.',details={'missing':sorted(missing),'unknown':sorted(extra)})
    for field,value in arguments.items():
        if field in ('filename','sha256','job_id','intent_file','intent_sha256','snapshot_file','snapshot_sha256','field','value','match','article','symbol_file'):
            if not isinstance(value,str):raise BridgeError('INVALID_ARGUMENT','Expected text argument.',details={'field':field})
        elif field in ('start','limit','page','symbol_index'):
            if type(value) is not int:raise BridgeError('INVALID_ARGUMENT','Expected an integer argument.',details={'field':field})
        elif field in ('instances','detail','compact'):
            if type(value) is not bool:raise BridgeError('INVALID_ARGUMENT','Expected a boolean argument.',details={'field':field})
        elif field=='source_hashes':
            if not isinstance(value,dict) or any(not isinstance(k,str) or not isinstance(v,str) for k,v in value.items()):raise BridgeError('INVALID_ARGUMENT','source_hashes must map file names to SHA-256 strings.')
