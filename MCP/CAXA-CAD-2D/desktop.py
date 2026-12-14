"""Local interactive front end. No server or CAD process needed."""
import json,os,sys,io
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
from PIL import Image,ImageTk
from core import DrawingSpec
from engineering import review
from exporter import export
from tools_extra import plate,preview
from shop import schedule
from rebuild import rebuild

class Studio:
    def __init__(self,win):
        self.win=win
        win.title('工程图审阅   /   CAXA 2D MCP    0.5.0')
        win.geometry('1120x740')
        win.minsize(900,710)
        self.spec=None
        self.page=1
        self.photo=None
        win.configure(bg='#10283e')
        tk.Label(win,text='  工程图审阅     /     DXF   +   PDF',font=('Microsoft YaHei UI',15,'bold'),bg='#10283e',fg='white',anchor='w',pady=13).pack(fill='x')
        body=ttk.Frame(win,padding=12)
        body.pack(fill='both',expand=True)
        menu=ttk.Frame(body,padding=(0,0,12,0))
        menu.pack(side='left',fill='y')
        def button(parent,title,fn):
            b=ttk.Button(parent,text=title,command=lambda:self.safe(fn))
            b.pack(fill='x',pady=3)
        ttk.Label(menu,text='均布孔板  ·  mm',font=('Microsoft YaHei UI',12,'bold')).pack(anchor='w')
        grid=ttk.Frame(menu)
        grid.pack(pady=8)
        self.params=[]
        for i,(key,val) in enumerate(zip(['板宽','板高','孔径','孔心边距','列数','行数'],[160,90,10,15,3,2])):
            ttk.Label(grid,text=key,width=12).grid(row=i,column=0,sticky='w',pady=2)
            entry=ttk.Entry(grid,width=14)
            entry.insert(0,str(val))
            entry.grid(row=i,column=1)
            self.params.append(entry)
        button(menu,'按参数生成孔板',self.build)
        for title,key in [('柜内元件与属性','panel'),('阶梯轴','shaft'),('装配与明细表','assembly'),('跨页端子','electrical')]:
            button(menu,title,lambda k=key:self.load(k))
        button(menu,'打开本地 JSON 图纸',self.open)
        button(menu,'CAXA 新建 EXB（当前页）',self.native)
        button(menu,'CAXA 读取 EXB / 转换 DXF',lambda:self.native(True))
        button(menu,'提取 PDF 或图片线段',self.extract)
        ttk.Separator(menu).pack(fill='x',pady=9)
        button(menu,'导出到新目录…',self.save)
        pane=ttk.Frame(body)
        pane.pack(side='left',fill='both',expand=True)
        bar=ttk.Frame(pane)
        bar.pack(fill='x')
        self.title=ttk.Label(bar,font=('Microsoft YaHei UI',11,'bold'))
        self.title.pack(side='left')
        for t,i in [('下一页',1),('上一页',-1)]:
            ttk.Button(bar,text=t,command=lambda n=i:self.safe(lambda:self.show(self.spec,self.page+n))).pack(side='right')
        self.canvas=tk.Label(pane,bg='#d9e3ec',width=1,height=1)
        self.canvas.pack(fill='both',expand=True,pady=9)
        self.canvas.bind('<Configure>',self.fit)
        self.status=ttk.Label(pane,wraplength=720)
        self.status.pack(anchor='w')
        self.safe(self.build)

    def safe(self,fn):
        try:fn()
        except Exception as exc:messagebox.showerror('未完成，当前图纸保持不变',str(exc)[:700])

    def build(self):
        vals=[(float if i<4 else int)(e.get()) for i,e in enumerate(self.params)]
        result=plate(*vals)
        self.show(DrawingSpec(**result['spec']))
        self.status.configure(text=self.status['text']+f"    净面积 {result['net_area_mm2']:.2f} mm²    切割长度 {result['cut_mm']:.2f} mm")

    def load(self,key):
        d=DrawingSpec.model_validate_json((Path(__file__).parent/'examples'/f'{key}.json').read_bytes())
        if key=='assembly':d=DrawingSpec(**schedule(d)['spec'])
        self.show(d)

    def open(self):
        f=filedialog.askopenfilename(filetypes=[('图纸规范','*.json')])
        if f:self.show(DrawingSpec.model_validate_json(Path(f).read_bytes()))

    def extract(self):
        from tkinter.simpledialog import askfloat
        f=filedialog.askopenfilename(filetypes=[('可信本地图纸','*.pdf *.png *.jpg *.jpeg')])
        if not f:return
        p=Path(f)
        scale=askfloat('输入校准比例','每 PDF 毫米对应模型毫米' if p.suffix.lower()=='.pdf' else '每像素对应模型毫米',minvalue=0.000001)
        if scale is None:return
        os.environ['CAXA_MCP_WORKSPACE']=str(p.parent)
        r=rebuild(p.name,scale,paper='A2')
        self.show(DrawingSpec(**r['spec']))
        self.status.configure(text='重建草稿，仅取首页直线。图像仅提取横竖线。请核对比例、断线、文字、圆弧及其他遗漏。')

    def show(self,d,page=1):
        if not 1<=page<=len(d.sheets):return
        info=review(d)
        pic=Image.open(io.BytesIO(preview(d,page).data)).convert('RGB')
        self.spec,self.page,self.photo=d,page,pic
        self.title.configure(text=f'{d.title}    ·    {page}/{len(d.sheets)}')
        self.status.configure(text=f"{d.sheets[page-1].paper}    图元 {len(d.sheets[page-1].entities)}    复核提示 {len(info['issues'])}    接线检查 {info['wiring']['status']}    仅供审阅")
        self.fit()

    def fit(self,event=None):
        if self.photo is None:return
        pic=self.photo.copy()
        pic.thumbnail((max(1,self.canvas.winfo_width()-18),max(1,self.canvas.winfo_height()-18)),Image.Resampling.LANCZOS)
        self.image=ImageTk.PhotoImage(pic)
        self.canvas.configure(image=self.image)

    def native(self,external=False):
        import jobs,threading,queue
        if external:
            f=filedialog.askopenfilename(filetypes=[('可信本地图纸','*.exb *.dxf')])
            if not f:return
            path=Path(f)
            os.environ['CAXA_MCP_WORKSPACE']=str(path.parent)
            args=dict(filename=path.name)
        else:
            folder=filedialog.askdirectory(mustexist=True)
            if not folder:return
            os.environ['CAXA_MCP_WORKSPACE']=folder
            args=dict(spec=self.spec,page=self.page)
        plan=jobs.plan(**args)
        if plan['app']['status']!='DETECTED':raise ValueError(str(plan['app']))
        if not messagebox.askyesno('CAXA 2024',f"将在所选目录下创建副本并启动独立会话。最多等待 160 秒。\n{plan['input']}"):return
        q=queue.Queue()
        wait=tk.Toplevel(self.win)
        wait.title('CAXA 2024')
        wait.transient(self.win)
        wait.grab_set()
        wait.protocol('WM_DELETE_WINDOW',lambda:None)
        ttk.Label(wait,text='正在操作图纸副本，请等待保存与回读…',padding=20).pack()
        bar=ttk.Progressbar(wait,mode='indeterminate')
        bar.pack(fill='x')
        bar.start()
        def worker():
            try:q.put(jobs.run_job(jobs.folder(plan['job_id']),plan,**args))
            except Exception as exc:q.put(exc)
        def poll():
            if q.empty():
                self.win.after(150,poll)
                return
            r=q.get()
            wait.destroy()
            if isinstance(r,Exception):
                messagebox.showerror('CAXA',str(r))
                return
            os.startfile(r['directory'])
            messagebox.showinfo('CAXA',r['status']+' '+r.get('error','请核对回读 DXF 和状态文件'))
        threading.Thread(target=worker).start()
        self.win.after(150,poll)

    def save(self):
        if not self.spec:return
        folder=filedialog.askdirectory(mustexist=True)
        if folder and messagebox.askyesno('导出审阅文件',f'将当前预览的全部 {len(self.spec.sheets)} 页保存为新文件夹？\n{folder}'):
            result=export(self.spec,Path(folder))
            os.startfile(result['directory'])

if __name__=='__main__':
    win=tk.Tk()
    studio=Studio(win)
    win.mainloop()
