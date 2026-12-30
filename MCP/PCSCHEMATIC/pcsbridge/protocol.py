"""One private STA worker per service, no listening socket or shared daemon."""
import json
import os
import queue
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from .errors import BridgeError

class NativeClient:
    def __init__(self,cfg):
        from .runtime_identity import RuntimeIdentity
        self.identity=RuntimeIdentity();self.cfg=cfg;self.process=None;self.responses=queue.Queue();self.mutex=threading.Lock()

    def _reader(self,stream,responses):
        try:
            for line in stream:
                try:responses.put(json.loads(line))
                except json.JSONDecodeError:responses.put({'error':{'code':'WORKER_PROTOCOL','message':'Non-JSON worker output.'}})
        finally:responses.put(None)

    def _start(self):
        if self.process and self.process.poll() is None:return
        self.responses=queue.Queue()
        stderr=(self.cfg.runtime/'native-stderr.log').open('ab')
        from .environment import vendor_environment
        env=vendor_environment(64,self.cfg.runtime);env['PYTHONIOENCODING']='utf-8';env['PYTHONDONTWRITEBYTECODE']='1'
        # Per-module generation cache only. No makepy is run against a shared cache.
        env['PYTHONPYCACHEPREFIX']=str(self.cfg.runtime/'pycache')
        root=Path(__file__).resolve().parents[1]
        self.process=subprocess.Popen([sys.executable,'-u',str(root/'native_worker.py')],
                                      stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,
                                      text=True,encoding='utf8',cwd=root,env=env,
                                      creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        stderr.close()
        threading.Thread(target=self._reader,args=(self.process.stdout,self.responses),daemon=True).start()

    def call(self,action,arguments=None):
        if not self.mutex.acquire(blocking=False):raise BridgeError('BUSY','A native operation is in progress.',retryable=True)
        try:
            source_identity=self.identity.check()
            self._start();request_id=uuid.uuid4().hex
            self.process.stdin.write(json.dumps({'id':request_id,'source_identity':source_identity,'config':self.cfg.worker_dict(),'action':action,'arguments':arguments or {}},ensure_ascii=False)+'\n')
            self.process.stdin.flush()
            try:response=self.responses.get(timeout=self.cfg.timeout)
            except queue.Empty:
                self._kill_bridge()
                raise BridgeError('TIMEOUT_UNKNOWN','Native operation timed out. Query its job receipt before retrying a write.',details={'request_id':request_id},retryable=False)
            if response is None:
                code=self.process.poll()
                self._kill_bridge()
                raise BridgeError('WORKER_EXITED','Native worker exited; no operation success is inferred.',details={'exit_code':code})
            if response.get('id')!=request_id:raise BridgeError('WORKER_PROTOCOL','Mismatched response identity.')
            if 'error' in response:
                e=response['error'];raise BridgeError(e['code'],e['message'],details=e.get('details'),retryable=e.get('retryable',False))
            return response['result']
        except (OSError,BrokenPipeError) as e:
            self._kill_bridge();raise BridgeError('DISCONNECTED','Bridge connection was lost.',details={'reason':str(e)},retryable=True) from e
        finally:self.mutex.release()

    def _kill_bridge(self):
        if self.process:
            if self.process.poll() is None:
                self.process.kill();self.process.wait(timeout=5)
            for stream in (self.process.stdin,self.process.stdout):
                if stream:stream.close()
            self.process=None
        # The worker's Windows job object owns only its launched CAD process.
        # Closing that handle on crash/timeout cleans that process, never a user's existing instance.

    def close(self):
        if self.process and self.process.poll() is None:
            try:self.call('disconnect')
            except BridgeError:pass
            try:self.process.stdin.close();self.process.wait(timeout=5)
            except (OSError,subprocess.TimeoutExpired):pass
        self._kill_bridge()
