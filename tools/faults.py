"""Fault injection for the shared bridge client. No TIA process is opened."""
import asyncio
import ctypes
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import anyio
from mcp import StdioServerParameters


async def run():
    source = Path(__file__).resolve().parents[1]/'MCP/Siemens-TIA-PLC/start_mcp.py'
    spec = importlib.util.spec_from_file_location('gateway',source)
    gateway = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gateway)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        with patch.object(gateway,'EXE',path/'missing.exe'):
            response = await gateway.forward('plc_health',{},path)
            assert response.structuredContent['status']=='BRIDGE_FAILED',response
        print('PASS missing executable')
        marker = path/'pid'
        code = 'import os,sys,time,pathlib;pathlib.Path(sys.argv[1]).write_text(str(os.getpid()));time.sleep(30)'
        params = StdioServerParameters(command=sys.executable, args=['-c',code,str(marker)])
        timeout = anyio.fail_after
        with patch.object(gateway,'StdioServerParameters',return_value=params), patch.object(anyio,'fail_after',side_effect=lambda n,**kw:timeout(1 if n==10 else n,**kw)):
            reply = await asyncio.wait_for(gateway.forward('plc_health',{},path),8)
        assert reply.structuredContent['status']=='BRIDGE_TIMEOUT',reply
        pid = int(marker.read_text())
        if os.name == 'nt':
            kernel = ctypes.WinDLL('kernel32',use_last_error=True)
            kernel.OpenProcess.restype = ctypes.c_void_p
            handle = kernel.OpenProcess(0x100000,False,pid)
            if handle:
                try:
                    assert kernel.WaitForSingleObject(ctypes.c_void_p(handle),1500)==0
                finally:
                    kernel.CloseHandle(ctypes.c_void_p(handle))
            else:
                assert ctypes.get_last_error()==87
        else:
            try: os.kill(pid,0)
            except ProcessLookupError: pass
            else: raise AssertionError('worker still alive')
        print('PASS stalled initialize; owned worker exited')


if __name__=='__main__':
    asyncio.run(run())
