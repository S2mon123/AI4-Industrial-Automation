import win32gui as w,win32process as wp,win32con as c,time,sys,subprocess
from pathlib import Path
def windows():
 a=[]
 w.EnumWindows(lambda h,_:a.append(h) if wp.GetWindowThreadProcessId(h)[1]==pid else None,None)
 return a
def children(h):
 a=[]
 w.EnumChildWindows(h,lambda i,_:a.append(i),None)
 return a
def wait(test,secs=25):
 for _ in range(secs*10):
  for h in windows():
   if w.GetWindowText(h)=='指定形文件':
    w.PostMessage(w.GetDlgItem(h,2654),c.BM_CLICK,0,0)
   elif test(h):return h
  time.sleep(.1)
 raise RuntimeError([(h,w.GetWindowText(h),[w.GetWindowText(i) for i in children(h) if w.GetClassName(i)=='Static'][:5]) for h in windows() if w.IsWindowVisible(h)])
def dialog(cmd,title,f):
 w.PostMessage(main,c.WM_COMMAND,cmd,0)
 h=wait(lambda h:w.GetWindowText(h)==title and w.IsWindowVisible(h))
 time.sleep(.3)
 edit=next(i for i in children(h) if w.GetClassName(i)=='Edit' and w.GetDlgCtrlID(i)==1148)
 w.SendMessage(edit,c.WM_SETTEXT,0,str(f))
 w.PostMessage(w.GetDlgItem(h,1),c.BM_CLICK,0,0)
 wait(lambda i:i==main and not w.IsWindow(h) and w.IsWindowEnabled(i))
 time.sleep(.55)
def launch(f):
 global pid,main
 si=subprocess.STARTUPINFO();si.dwFlags|=1;si.wShowWindow=0
 import os
 exe=Path(os.getenv('CAXA_INSTALL_ROOT',''))/'Bin64'/'CDRAFT_M.exe'
 if not exe.is_absolute() or not exe.is_file():raise FileNotFoundError('CAXA_INSTALL_ROOT')
 p=subprocess.Popen([str(exe),str(f)],cwd=str(exe.parent),startupinfo=si)
 pid=p.pid
 main=wait(lambda h:w.GetWindowText(h).startswith('CAXA CAD 电子图板') and '[' in w.GetWindowText(h) and w.IsWindowEnabled(h))
 time.sleep(1.5)
 wait(lambda h:h==main and w.IsWindowEnabled(h))
def close():
 w.PostMessage(main,c.WM_COMMAND,0xE102,0)
 wait(lambda h:h==main and '[' not in w.GetWindowText(h) and w.IsWindowEnabled(h))
def finish():
 if '[' not in w.GetWindowText(main):w.PostMessage(main,c.WM_CLOSE,0,0)
def convert(source,output):
 import hashlib,shutil,uuid
 src=Path(source).resolve(strict=True)
 if src.suffix.casefold()!='.dxf' or src.stat().st_size>50000000:raise ValueError('请选择本地 DXF，最大 50 MB')
 folder=Path(output).resolve(strict=True)/('EXB-'+uuid.uuid4().hex[:10])
 folder.mkdir()
 f=folder/'source.dxf'
 shutil.copyfile(src,f)
 target=folder/'converted.exb'
 try:
  launch(f)
  time.sleep(2)
  dialog(0xE104,'另存文件',target)
  for _ in range(160):
   if target.exists() and target.stat().st_size>1024:break
   time.sleep(.2)
  time.sleep(1)
  close()
  if target.read_bytes()[:8]!=bytes.fromhex('d0cf11e0a1b11ae1'):raise ValueError('EXB 文件头校验失败')
  dialog(0xE101,'打开',target)
  time.sleep(2)
  wait(lambda i:i==main and w.IsWindowEnabled(i) and ('converted.exb' in w.GetWindowText(i).lower() or any('converted.exb' in w.GetWindowText(j).lower() for j in children(i))),15)
  close()
  finish()
  return dict(output=str(target),sha256=hashlib.sha256(target.read_bytes()).hexdigest(),route='DXF_IMPORT',reopened=True)
 except Exception:
  if 'main' in globals() and w.IsWindow(main) and wp.GetWindowThreadProcessId(main)[1]==pid:w.ShowWindow(main,5)
  raise
if __name__=='__main__':
 if len(sys.argv)==3:print(convert(sys.argv[1],sys.argv[2]))
 else:
  from tkinter import Tk,filedialog,messagebox
  import os
  root=Tk();root.withdraw()
  f=filedialog.askopenfilename(title='选择可信 DXF 图纸',filetypes=[('DXF','*.dxf')])
  folder=filedialog.askdirectory(title='选择输出目录') if f else ''
  if folder:
   try:
    info=convert(f,folder)
    os.startfile(str(Path(info['output']).parent))
   except Exception as e:messagebox.showerror('转换未完成，请检查 CAXA 窗口',str(e)[:400])
