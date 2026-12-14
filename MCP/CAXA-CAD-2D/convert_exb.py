import win32gui as w,win32process as wp,win32con as c,time,sys,subprocess
from pathlib import Path
from host import discover
import ctypes, json, hashlib
fallback=False
def windows():
 a=[]
 w.EnumWindows(lambda h,_:a.append(h) if wp.GetWindowThreadProcessId(h)[1]==pid else None,None)
 return a
def children(h):
 a=[]
 w.EnumChildWindows(h,lambda i,_:a.append(i),None)
 return a
def wait(test,secs=35):
 global fallback
 for _ in range(secs*10):
  for h in windows():
   if w.GetWindowText(h)=='指定形文件':
    fallback=True
    w.PostMessage(w.GetDlgItem(h,2654),c.BM_CLICK,0,0)
   elif test(h):return h
  time.sleep(.1)
 raise RuntimeError([(h,w.GetWindowText(h),[w.GetWindowText(i) for i in children(h) if w.GetClassName(i)=='Static'][:5]) for h in windows() if w.IsWindowVisible(h)])
def dialog(cmd,title,f):
 w.PostMessage(main,c.WM_COMMAND,cmd,0)
 h=wait(lambda h:w.GetWindowText(h)==title and w.IsWindowVisible(h))
 time.sleep(.3)
 if cmd==0xE104:
  if f.exists():raise FileExistsError(f)
  box=w.GetDlgItem(h,1136)
  def choice(idx):
   length=w.SendMessage(box,c.CB_GETLBTEXTLEN,idx,0)
   if not 0<=length<1024:raise ValueError('format list')
   text=ctypes.create_unicode_buffer(length+1)
   ctypes.windll.user32.SendMessageW(ctypes.c_void_p(box),c.CB_GETLBTEXT,idx,ctypes.byref(text))
   return text.value.lower()
  ext=f.suffix.lower()
  version='2010' if ext=='.dxf' else '2024'
  idx=next(i for i in range(w.SendMessage(box,c.CB_GETCOUNT,0,0)) if ext in choice(i) and version in choice(i))
  w.SendMessage(box,c.CB_SETCURSEL,idx,0)
  for notice in (c.CBN_SELENDOK,c.CBN_SELCHANGE,c.CBN_CLOSEUP):
   w.SendMessage(w.GetParent(box),c.WM_COMMAND,1136|(notice<<16),box)
  time.sleep(.3)
  if w.SendMessage(box,c.CB_GETCURSEL,0,0)!=idx:raise RuntimeError('format mismatch')
 edit=next(i for i in children(h) if w.GetClassName(i)=='Edit' and w.GetDlgCtrlID(i)==1148)
 w.SendMessage(edit,c.WM_SETTEXT,0,str(f))
 w.PostMessage(w.GetDlgItem(h,1),c.BM_CLICK,0,0)
 wait(lambda i:i==main and not w.IsWindow(h) and w.IsWindowEnabled(i))
 time.sleep(.55)
def launch(f):
 global pid,main,process
 si=subprocess.STARTUPINFO();si.dwFlags|=1;si.wShowWindow=0
 import os
 host=discover()
 if host['status']!='DETECTED':raise RuntimeError(host['status'])
 exe=Path(host['exe'])
 if not exe.is_absolute() or not exe.is_file():raise FileNotFoundError('CAXA_INSTALL_ROOT')
 p=subprocess.Popen([str(exe),str(f)],cwd=str(exe.parent),startupinfo=si)
 process=p
 pid=p.pid
 main=wait(lambda h:w.GetWindowText(h).startswith('CAXA CAD 电子图板') and '[' in w.GetWindowText(h) and w.IsWindowEnabled(h))
 time.sleep(1.5)
 wait(lambda h:h==main and w.IsWindowEnabled(h))
 (f.parent/'session.json').write_text(json.dumps(dict(pid=pid,document=f.name,version=host['version'])),encoding='utf8')
def close():
 w.PostMessage(main,c.WM_COMMAND,0xE102,0)
 wait(lambda h:h==main and '[' not in w.GetWindowText(h) and w.IsWindowEnabled(h))
def finish():
 if '[' not in w.GetWindowText(main):w.PostMessage(main,c.WM_CLOSE,0,0)
def identify(path):
 def matches(h):
  if h!=main or not w.IsWindowEnabled(main):return False
  titles=[w.GetWindowText(main)]+[w.GetWindowText(i) for i in children(main) if w.GetClassName(i)=='Static']
  return any(str(path).casefold() in t.casefold() for t in titles) or any(path.name.casefold() in t.casefold() for t in titles) and '[' in titles[0]
 wait(matches)
 time.sleep(.8)
 if not matches(main):raise RuntimeError('document changed')

def stable(f):
 old=-1
 for _ in range(100):
  if f.exists():
   now=f.stat().st_size
   if now>512 and old==now:return
   old=now
  time.sleep(.4)
 raise TimeoutError('output not ready')

def run(src):
 global fallback
 fallback=False
 folder=src.parent
 target=folder/'drawing.exb'
 review=folder/'readback.dxf'
 launch(src)
 identify(src)
 if src.suffix.lower()=='.dxf':
  dialog(0xE104,'另存文件',target)
  stable(target)
  time.sleep(1)
  close()
  with target.open('rb') as f:
   if f.read(8)!=bytes.fromhex('d0cf11e0a1b11ae1'):raise ValueError('EXB signature')
  dialog(0xE101,'打开',target)
  identify(target)
 else:target=src
 identify(target)
 dialog(0xE104,'另存文件',review)
 stable(review)
 time.sleep(1)
 close()
 finish()
 import ezdxf
 from collections import Counter
 doc=ezdxf.readfile(review)
 counts=dict(Counter(e.dxftype() for e in doc.modelspace()))
 if not counts:raise RuntimeError('empty readback')
 return dict(pid=pid,exb=target.name,dxf=review.name,counts=counts,font_fallback=fallback,
             exb_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
             dxf_sha256=hashlib.sha256(review.read_bytes()).hexdigest())

if __name__=='__main__':
 try:
  data=run(Path(sys.argv[1]).resolve(strict=True))
  print(json.dumps(data))
 except Exception:
  if 'main' in globals() and w.IsWindow(main) and wp.GetWindowThreadProcessId(main)[1]==pid:w.ShowWindow(main,5)
  raise
