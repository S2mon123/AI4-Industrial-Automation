"""Vendor COM adapter. Only explicitly selected, privately launched instances are used."""
import csv
import gc
import hashlib
import json
import subprocess
import time
import uuid
from pathlib import Path
from .config import local_path
from .discovery import selected
from .errors import BridgeError
from .environment import vendor_environment
from .versions import native_profile

def items(collection, limit=50000):
    count=int(collection.Count)
    if not 0<=count<=limit:raise BridgeError('RESOURCE_LIMIT','Native collection exceeds limit.',details={'count':count})
    return [collection.Item(i) for i in range(count)]

def invoke_out(obj,name,outtypes,*args):
    import pythoncom
    # Vendor methods return void plus typed out arguments. No global makepy cache.
    types=tuple((pythoncom.VT_I4,1) for _ in args)+tuple((t|pythoncom.VT_BYREF,2) for t in outtypes)
    return obj._oleobj_.InvokeTypes(obj._oleobj_.GetIDsOfNames(name),0,pythoncom.DISPATCH_METHOD,
                                   (pythoncom.VT_VOID,0),types,*args)

def text_layout_row(text):
    import pythoncom
    font=text.Font
    return {'value':str(text.Value),'position_mm':[x/1000 for x in invoke_out(text,'GetPosition',[pythoncom.VT_I4]*3)],
            'rotation':int(text.Rotation),'height_mm':int(font.Height)/10,'font':str(font.Name),'origin':int(text.Origin)}

def reference_layout_row(reference):
    import pythoncom
    value=str(reference.Value)
    try:
        point=reference.Position
        return {'value':value,'position_mm':[int(point.X)/1000,int(point.Y)/1000,int(point.Z)/1000],'position_read_status':'PASS'}
    except pythoncom.com_error as e:
        if getattr(e,'hresult',None)!=-2147312566:raise
        # An optional display coordinate uses a vendor COM record whose stale
        # registration can fail. Keep the actual reference value and explicit
        # missing-coordinate evidence; do not abort electrical list capture.
        return {'value':value,'position_mm':None,'position_read_status':'BLOCKED','hresult':e.hresult,'reason':'V17 reference Position record could not be marshaled; no display coordinate is assumed.'}

def symbol_row(s):
    import pythoncom
    position=invoke_out(s,'GetPosition',[pythoncom.VT_I4]*3)
    name_layout=text_layout_row(s.SymbolTexts.NameText)
    reference=s.Reference if int(s.SymbolType1)==10 else None
    return {'handle':int(s.Handle),'name':str(s.FullName),'library':str(s.LibType.Name),'name_text_layout':name_layout,
            'source_function_id':str(s.ApplicationDataReadString('EngiAxisReference','SourceFunctionId','')),
            'engiaxis_role':str(s.ApplicationDataReadString('EngiAxisMechanical','Role','')),
            'reference_text_layout':reference_layout_row(reference) if reference is not None else None,
            'type':str(s.SymbolTexts.TypeText.Value),'article':str(s.SymbolTexts.ArticleText.Value),
            'position_mm':[x/1000 for x in position],'rotation':int(s.Rotation),
            'scale_factor':float(s.ScaleFactor),
            'symbol_type':int(s.SymbolType1),'component_group':int(s.ComponentGroupNo),'component_position':int(s.ComponentPosNo),
            'state':int(s.State),
            'with_reference':bool(s.WithReference),'pins':[{'index':i,'handle':int(c.Handle),'name':str(c.PinName),'function':connection_function(c),'electrical':bool(c.IsElectrical),
             'position_mm':[x/1000 for x in invoke_out(c,'GetPosition',[pythoncom.VT_I4]*3)]} for i,c in enumerate(items(s.Connections,2048))]}

def connection_function(connection):
    text=connection.ConnectionTexts.FunctionText
    # Signal symbols legitimately have no FunctionText COM object. Null means absent,
    # distinct from a present empty text; COM exceptions still propagate.
    return str(text.Value) if text is not None else None

def cad_processes():
    import ctypes
    from ctypes import wintypes as w
    class ENTRY(ctypes.Structure):
        _fields_=[('size',w.DWORD),('usage',w.DWORD),('pid',w.DWORD),('heap',ctypes.c_size_t),
                  ('module',w.DWORD),('threads',w.DWORD),('parent',w.DWORD),('priority',w.LONG),('flags',w.DWORD),('exe',w.WCHAR*260)]
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateToolhelp32Snapshot.restype=w.HANDLE
    k.Process32FirstW.argtypes=[w.HANDLE,ctypes.POINTER(ENTRY)]
    k.Process32NextW.argtypes=[w.HANDLE,ctypes.POINTER(ENTRY)]
    k.CloseHandle.argtypes=[w.HANDLE]
    h=k.CreateToolhelp32Snapshot(2,0);e=ENTRY();e.size=ctypes.sizeof(e);result=[]
    try:
        ok=k.Process32FirstW(h,ctypes.byref(e))
        while ok:
            if e.exe.casefold()=='pcselcad.exe':result.append(e.pid)
            ok=k.Process32NextW(h,ctypes.byref(e))
    finally:k.CloseHandle(h)
    return result

class Adapter:
    def __init__(self,cfg):
        self.profile=native_profile(cfg.expected_major)
        self.cfg=cfg;self.app=None;self.process=None;self.job=None;self.mutex=None
        self.library=None;self.session=None
        self.application_identity={};self._identity_api_blocked=None

    def connect(self):
        import pythoncom, win32com.client, win32com.client.dynamic
        import win32api, win32event, win32job
        evidence=selected(self.cfg)
        if self.app:
            return {'native_session':True,'session':self.session,'documents':int(self.app.Documents.Count),'executable':evidence,'tier':'native-COM'}
        if not self.cfg.native_launch:raise BridgeError('LAUNCH_DISABLED','Enable native_launch for a private instance; no implicit attach or registration is performed.')
        from .installation import check
        private_installation=check(self.cfg,evidence)
        self.mutex=win32event.CreateMutex(None,True,'Local\\EngiAxis-PCSCHEMATIC-native-owner')
        if win32api.GetLastError()==183:
            self.mutex.Close();self.mutex=None
            raise BridgeError('BUSY','Another bridge owns the PCSCHEMATIC session.',retryable=True)
        existing=cad_processes()
        if existing:
            self.disconnect()
            raise BridgeError('INSTANCE_CONFLICT','An existing PCSCHEMATIC process must be kept separate.',details={'pids':existing})
        self.library=pythoncom.LoadTypeLib(evidence['typelib'])
        classes={self.library.GetDocumentation(i)[0]:str(self.library.GetTypeInfo(i).GetTypeAttr().iid)
                 for i in range(self.library.GetTypeInfoCount()) if self.library.GetTypeInfo(i).GetTypeAttr().typekind==5}
        clsid=classes.get(self.profile.application_coclass)
        if not clsid:raise BridgeError('TYPELIB_UNSUPPORTED','The selected type library has no Application coclass.')
        self.job=win32job.CreateJobObject(None,'')
        info=win32job.QueryInformationJobObject(self.job,win32job.JobObjectExtendedLimitInformation)
        info['BasicLimitInformation']['LimitFlags']=win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(self.job,win32job.JobObjectExtendedLimitInformation,info)
        si=subprocess.STARTUPINFO();si.dwFlags|=subprocess.STARTF_USESHOWWINDOW;si.wShowWindow=0
        self.process=subprocess.Popen([str(self.cfg.executable),'/automation'],cwd=self.cfg.executable.parent,startupinfo=si,env=vendor_environment(evidence['bits'],self.cfg.runtime))
        win32job.AssignProcessToJobObject(self.job,int(self.process._handle))
        last=None
        for _ in range(80):
            if self.process.poll() is not None:break
            try:
                try:raw=pythoncom.GetActiveObject(clsid).QueryInterface(pythoncom.IID_IDispatch)
                except pythoncom.com_error:
                    # A newly launched vendor server may publish its class factory before its ROT entry.
                    raw=pythoncom.CoCreateInstance(clsid,None,pythoncom.CLSCTX_LOCAL_SERVER,pythoncom.IID_IDispatch)
                self.app=win32com.client.dynamic.Dispatch(raw)
                count=int(self.app.Documents.Count)
                system=Path(self.app.Preferences.Folders(-1)).resolve()
                if system!=self.cfg.executable.parent.resolve():
                    self.app=None
                    raise BridgeError('SESSION_MISMATCH','COM server reports a different installation.',details={'system':str(system)})
                self._assert_owned()
                self.session=uuid.uuid4().hex
                (self.cfg.runtime/'owned-session.json').write_text(json.dumps({'session':self.session,'pid':self.process.pid,'exe':str(self.cfg.executable)}),encoding='utf8')
                return {'native_session':True,'session':self.session,'documents':count,'pid':self.process.pid,
                        'executable':evidence,'clsid':clsid,'application_identity':self.application_identity,'installation':private_installation,'tier':'native-COM'}
            except BridgeError:
                self.disconnect();raise
            except Exception as e:
                last=e;self.app=None;pythoncom.PumpWaitingMessages();time.sleep(.2)
        self.disconnect()
        raise BridgeError('COM_UNAVAILABLE','Private native instance did not become ready.',details={'reason':str(last)},retryable=True)

    def disconnect(self):
        import win32event
        self.app=None;self.library=None;gc.collect()
        # No Quit is sent to any unknown application. Job handle contains our exact child only.
        if self.job:self.job.Close();self.job=None
        if self.process:
            try:self.process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.process.terminate();self.process.wait(timeout=4)
            self.process=None
        if self.mutex:
            win32event.ReleaseMutex(self.mutex);self.mutex.Close();self.mutex=None
        self.session=None
        return {'native_session':False,'owned_process_cleaned':True}

    def _open(self,path):
        self.connect()
        self._assert_owned()
        doc=self.app.Documents.Open(str(path))
        self._verify_document(doc,path)
        return doc

    def _assert_owned(self):
        if not self.process or self.process.poll() is not None:raise BridgeError('DISCONNECTED','Owned native process is not running.')
        foreign=[pid for pid in cad_processes() if pid!=self.process.pid]
        if foreign:raise BridgeError('INSTANCE_CONFLICT','Another CAD instance appeared; native actions stopped.',details={'pids':foreign})
        import win32api,win32process
        process=win32api.OpenProcess(0x0400|0x0010,False,self.process.pid)
        try:executable=Path(win32process.GetModuleFileNameEx(process,0)).resolve()
        finally:process.Close()
        if executable!=self.cfg.executable.resolve():raise BridgeError('SESSION_MISMATCH','Owned process executable identity changed.')
        if Path(self.app.Preferences.Folders(-1)).resolve()!=executable.parent:raise BridgeError('SESSION_MISMATCH','COM application installation differs from owned process.')
        if self._identity_api_blocked is None:
            try:
                import pythoncom,win32com.client.dynamic
                ti=next(self.library.GetTypeInfo(i) for i in range(self.library.GetTypeInfoCount()) if self.library.GetDocumentation(i)[0]=='IPCsApplication2')
                extended=win32com.client.dynamic.Dispatch(self.app._oleobj_.QueryInterface(ti.GetTypeAttr().iid,pythoncom.IID_IDispatch))
                window=int(extended.Application.GetMainWindowHandle()) & 0xffffffff
                pid=win32process.GetWindowThreadProcessId(window)[1]
                if pid!=self.process.pid:raise BridgeError('SESSION_MISMATCH','Native application window belongs to another process.')
                self.application_identity={'method':'native-main-window','pid':pid,'hwnd':window,'native_hwnd_api_status':'PASS'}
            except BridgeError:raise
            except Exception as e:
                if getattr(e,'hresult',None) not in (-2147312566,-2147467262) and not isinstance(e,AttributeError):raise
                self._identity_api_blocked=str(e)
        if self._identity_api_blocked:
            self.application_identity={'method':'exclusive-owned-process-and-installation','pid':self.process.pid,'executable':str(executable),
                                       'native_hwnd_api_status':'BLOCKED','diagnostic':self._identity_api_blocked,
                                       'document_hwnd_pid_required':True}

    def _verify_document(self,doc,path):
        self._assert_owned()
        import win32process
        pid=win32process.GetWindowThreadProcessId(int(doc.WindowHandle))[1]
        if pid!=self.process.pid:
            raise BridgeError('SESSION_MISMATCH','Document belongs to a different process.',details={'pid':pid})
        if Path(doc.FullName).resolve()!=Path(path).resolve():raise BridgeError('DOCUMENT_MISMATCH','Native document identity differs from requested file.')
        return True

    def _new(self,template,target):
        self.connect();self._assert_owned()
        doc=self.app.Documents.Add(str(template),str(target))
        self._verify_document(doc,target)
        return doc

    def _load_library(self,doc,filename):
        self._verify_document(doc,Path(doc.FullName))
        filename=local_path(filename,exists=True)
        if filename.suffix.casefold()!='.sym':raise BridgeError('FORMAT_UNSUPPORTED','Only an explicit SYM file may be loaded.')
        library=doc.Drawing.LibTypes.Load(str(filename))
        self._verify_document(doc,Path(doc.FullName))
        return library

    def inspect(self,path,detail=False):
        doc=self._open(path)
        try:
            return self._inventory(doc,path,detail)
        finally:doc.Close(False,'')

    def _inventory(self,doc,path,detail):
        import pythoncom,win32process
        self._verify_document(doc,path)
        pages=[]
        for i,p in enumerate(items(doc.Drawing.Pages,250),1):
            if detail:
                with (self.cfg.runtime/'capture-pages.jsonl').open('a',encoding='utf8') as stream:stream.write(json.dumps({'page':i,'stage':'inventory-start','source_sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest()})+'\n')
            row={'page':i,'number':str(p.PageNumber),'title':str(p.Title),'page_function':int(p.PageFunction),
                 'ref_des_location':str(p.RefDesLocation),'ref_des_function':str(p.RefDesFunction),
                 'symbol_count':int(p.Symbols.Count),'line_count':int(p.Lines.Count)}
            if detail:
                definitions=list(doc.Drawing.PageDataDefs or ())
                row['page_data']={key:str(p._oleobj_.Invoke(p._oleobj_.GetIDsOfNames('PageData'),0,2,1,j)) for j,key in enumerate(definitions)}
                header=p.PageHeader
                row['page_header_library']=str(header.LibType.Name) if header is not None else None
            if detail:
                row['texts']=[{'handle':int(t.Handle),'value':str(t.Value),'font':str(t.Font.Name),'height_mm':int(t.Font.Height)/10,
                               'position_mm':[v/1000 for v in invoke_out(t,'GetPosition',[pythoncom.VT_I4]*3)],'rotation':int(t.Rotation)} for t in items(p.Texts,2000)]
                row['symbols']=[symbol_row(s) for s in items(p.Symbols,5000)]
                row['lines']=[{'handle':int(l.Handle),'electrical':bool(l.IsElectrical),'signals_joined':bool(l.IsSignalsJoined),
                              'point_handles':[int(pt.Handle) for pt in items(l.Points,1000)],
                              'points_mm':[[x/1000 for x in invoke_out(pt,'GetPosition',[pythoncom.VT_I4]*3)] for pt in items(l.Points,1000)]} for l in items(p.Lines,10000)]
                joins=p.Joins
                row['joins']=[[int(pt.Handle) for pt in items(join,2000)] for join in items(joins,10000)] if joins else []
            pages.append(row)
        return {'file':str(path),'sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest(),'title':str(doc.Drawing.Title),'pages':pages,
                'library_count':int(doc.Drawing.LibTypes.Count),'tier':'native-COM','native_session':True,
                'identity':{'session':self.session,'document_pid':win32process.GetWindowThreadProcessId(int(doc.WindowHandle))[1],
                            'document_fullname':str(doc.FullName),'application':self.application_identity}}

    def capture(self,path):
        started=time.monotonic()
        def progress(stage,**data):
            with (self.cfg.runtime/'capture-progress.jsonl').open('a',encoding='utf8') as stream:
                stream.write(json.dumps({'source_sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest(),'stage':stage,'elapsed_seconds':round(time.monotonic()-started,3),**data})+'\n')
        progress('open')
        doc=self._open(path)
        try:
            snapshot=self._inventory(doc,path,True)
            progress('inventory-complete',pages=len(snapshot['pages']))
            # This immutable cache belongs to this one open document. No native mutation
            # occurs between inventory and list generation; handles never cross sessions.
            symbols={s['handle']:s for p in snapshot['pages'] for s in p['symbols']}
            snapshot['native_lists']=self._lists_document(doc,path,symbols)['lists']
            snapshot['capture_scope']='single-open-document'
            progress('lists-complete')
            return snapshot
        finally:doc.Close(False,'')

    def read_library(self,filename):
        self.connect()
        # CreateVirtualPage lacks a Drawing dispatch member in the V17 instance.
        # Use an unsaved private document and discard it instead.
        doc=self._new('',self.cfg.runtime/('library-'+uuid.uuid4().hex+'.pro'))
        try:
            lib=self._load_library(doc,filename)
            return {'name':str(lib.Name),'title':str(lib.Title),'pins':int(lib.Connections.Count),
                    'electrical':bool(lib.IsElectrical),'mechanical':bool(lib.IsMechanical),
                    'pin_details':[{'index':i,'name':str(c.PinName),'conducting':bool(c.IsElectrical),
                                    'position_mm':[x/1000 for x in invoke_out(c,'GetPosition',[3]*3)]}
                                   for i,c in enumerate(items(lib.Connections,2048))],'tier':'native-COM'}
        finally:doc.Close(False,'')

    def database_info(self):
        self.connect();db=self.app.ActiveComponentDatabase
        if not db:raise BridgeError('DATABASE_UNAVAILABLE','The native application has no active component database.')
        safe={}
        for segment in str(db.DatabaseString).split(';'):
            key,sep,value=segment.partition('=')
            if sep and key.strip().casefold() in ('provider','data source','driver','dbq','mode'):
                safe[key.strip()]=value.strip()
        return {'active':bool(db.Active),'table':str(db.TableComponents),'database_file':str(db.DatabaseFile),
                'alias':str(db.DatabaseAlias),'connection_metadata':safe,'tier':'native-component-database-info'}

    def feature_probe(self,folder):
        """Bounded supported-API probes in a new task-owned file, never arbitrary execution."""
        import pythoncom,win32com.client.dynamic
        self.connect();self.cfg.writable();target=folder/'native-features.pro';doc=self._new('',target)
        report={};self._probe_legacy=None
        def probe(name,action):
            try:report[name]={'status':'PASS','result':action()}
            except Exception as e:report[name]={'status':'BLOCKED','error':str(e),'hresult':getattr(e,'hresult',None)}
        try:
            page=doc.Drawing.Pages.Item(0);page.Title='Native 0.4 API probes'
            def text():
                t=page.Texts.AddXYZ(30000,250000,0,'Native text: slide clamp / 原生文字')
                t.Font.Name='Arial';t.Font.Height=35;t.Color=0
                return {'value':str(t.Value),'font':str(t.Font.Name),'height_tenth_mm':int(t.Font.Height),'position':list(invoke_out(t,'GetPosition',[pythoncom.VT_I4]*3))}
            probe('native_text_AddXYZ',text)
            probe('available_fonts',lambda:list(self.app.AvailableFonts)[:100])
            def font_last():
                t=page.Texts.AddXYZ(30000,235000,0,'Chinese 字体 font-last test')
                t.Font.Height=35;t.Font.Bold=True;t.Font.Name='Arial'
                return {'name':str(t.Font.Name),'pcs_font':bool(t.Font.IsPCschematicFont)}
            probe('font_name_set_last',font_last)
            def grouping():
                specs=[('coil','EN60617/07-15-01.SYM'),('main','EN60617/H7302-01.SYM')]
                rows=[]
                for i,(role,filename) in enumerate(specs):
                    path=self.cfg.executable.parent/'SYMBOL'/filename
                    if not path.is_file():raise ValueError('Vendor probe symbol not found: '+str(path))
                    lib=self._load_library(doc,path);s=page.Symbols.Add(lib)
                    s.SetPosition(100000+i*100000,150000,0);s.SymbolTexts.NameText.Value='-K_PROBE';s.ComponentGroupNo=1
                    s.SymbolTexts.TypeText.Value='3RT1015-2BB42';s.SymbolTexts.ArticleText.Value='4011209296428';s.WithReference=True
                    rows.append({'role':role,'symbol_type':int(s.SymbolType1),'name':str(s.FullName),'group':int(s.ComponentGroupNo),'reference':str(s.Reference.Value) if s.Reference else None})
                listing=doc.Drawing.Lists.CreateComponentList('')
                return {'symbols':rows,'native_component_rows':int(listing.Count)}
            probe('same_device_group',grouping)
            def connection_identity():
                lib=self._load_library(doc,self.cfg.executable.parent/'SYMBOL/EN60617/07-02-01.SYM')
                a=page.Symbols.Add(lib);a.SetPosition(50000,100000,0);a.SymbolTexts.NameText.Value='-S_PROBE_A'
                b=page.Symbols.Add(lib);b.SetPosition(100000,100000,0);b.SymbolTexts.NameText.Value='-S_PROBE_B'
                source=a.Connections.Item(0);dest=b.Connections.Item(0)
                line=page.Lines.Add();line.IsElectrical=True
                before=int(line.Points.Count);line.ConnectTo(source);middle=int(line.Points.Count);line.ConnectTo(dest)
                page.CreateJoins()
                return {'line':int(line.Handle),'source_pin':int(source.Handle),'target_pin':int(dest.Handle),'before_points':before,'after_source':middle,
                        'points':[{'handle':int(p.Handle),'status':int(p.LStatus),'position':list(invoke_out(p,'GetPosition',[pythoncom.VT_I4]*3))} for p in items(line.Points)],
                        'native_joins':[[int(p.Handle) for p in items(j)] for j in items(page.Joins)] if page.Joins else []}
            probe('ConnectTo_native_identity',connection_identity)
            # The public type library contains the legacy Application getter. Test dispatch
            # on that exact documented DISPID without registering or patching a type library.
            def legacy():
                ti=next(self.library.GetTypeInfo(i) for i in range(self.library.GetTypeInfoCount()) if self.library.GetDocumentation(i)[0]=='IPCsApplication2')
                f=next(ti.GetFuncDesc(j) for j in range(ti.GetTypeAttr().cFuncs) if ti.GetNames(ti.GetFuncDesc(j).memid)[0]=='Application')
                raw=self.app._oleobj_.InvokeTypes(f.memid,0,2,(9,0),())
                obj=win32com.client.dynamic.Dispatch(raw);self._probe_legacy=obj
                return {'dispid':f.memid,'window':int(obj.GetMainWindowHandle())}
            probe('legacy_application_dispatch',legacy)
            def legacy_factory():
                import winreg
                clsid=next(self.library.GetTypeInfo(i).GetTypeAttr().iid for i in range(self.library.GetTypeInfoCount()) if self.library.GetDocumentation(i)[0]=='App')
                try:
                    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,'CLSID\\'+str(clsid)+'\\LocalServer32',0,winreg.KEY_READ|winreg.KEY_WOW64_32KEY) as key:
                        command=winreg.QueryValue(key,None).strip('" ')
                        if Path(command).is_file() and Path(command).resolve()!=self.cfg.executable.resolve():raise ValueError('Legacy activation might launch another installation; probe refused.')
                except FileNotFoundError:pass
                raw=pythoncom.CoCreateInstance(clsid,None,pythoncom.CLSCTX_LOCAL_SERVER,pythoncom.IID_IDispatch)
                obj=win32com.client.dynamic.Dispatch(raw)
                window=int(obj.GetMainWindowHandle());self._probe_legacy=obj
                return {'window':window}
            probe('legacy_live_class_factory',legacy_factory)
            def update_db():
                path=self.cfg.executable.parent/'SYMBOL/MISC/SUPPORT.SYM';lib=self._load_library(doc,path)
                s=page.Symbols.Add(lib);s.SetPosition(100000,70000,0);s.SymbolTexts.NameText.Value='-A_PROBE'
                s.SymbolTexts.ArticleText.Value='6940408100312';before=int(page.Symbols.Count)
                applied=bool(s.UpdateFromDatabase(0))
                return {'applied':applied,'symbol_count_before':before,'after':int(page.Symbols.Count),'library':str(s.LibType.Name),'pins':int(s.Connections.Count),'type':str(s.SymbolTexts.TypeText.Value)}
            probe('native_update_cpu_from_database',update_db)
            doc.Saved=False;doc.SaveAs(str(target))
        finally:doc.Close(False,'')
        report['reopened']=self.inspect(target,True)
        (folder/'feature-results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
        return {'report':report,'file':str(target),'status':'PARTIAL' if any(v.get('status')=='BLOCKED' for v in report.values() if isinstance(v,dict)) else 'PASS'}

    def build(self,plan,target):
        started=time.monotonic()
        target.parent.mkdir(parents=True,exist_ok=True)
        def progress(stage,**data):
            with (target.parent/'native-progress.jsonl').open('a',encoding='utf8') as stream:
                stream.write(json.dumps({'stage':stage,'elapsed_seconds':round(time.monotonic()-started,3),**data})+'\n')
        progress('connect')
        self.connect();self.cfg.writable()
        if target.exists():raise BridgeError('EXISTS','Native target already exists; overwrite is refused.')
        target.parent.mkdir(parents=True,exist_ok=True)
        doc=self._new('',target)
        try:
            progress('new-document')
            doc.Drawing.Title=plan['title']
            if plan.get('page_data_definitions'):
                definitions=list(doc.Drawing.PageDataDefs or ())
                for field in plan['page_data_definitions']:
                    if field not in definitions:definitions.append(field)
                doc.Drawing.PageDataDefs=tuple(definitions)
                if list(doc.Drawing.PageDataDefs)!=definitions:raise BridgeError('NATIVE_HEADER_FAILED','Native page-data definitions did not persist.')
            available_fonts=set(self.app.AvailableFonts)
            created=[];placed={};page_objects={};placed_specs={};applied_corrections=[]
            groups={device['id']:i+1 for i,device in enumerate(plan.get('devices',[]))}
            for page_index,spec in enumerate(plan['pages']):
                progress('page-start',page=page_index+1)
                p=doc.Drawing.Pages.Item(0) if page_index==0 and doc.Drawing.Pages.Count==1 else doc.Drawing.Pages.Add(0,'')
                p.Title=spec['title'];p.PageNumber=spec['number'];symbols={}
                if spec.get('page_data'):
                    definitions=list(doc.Drawing.PageDataDefs)
                    for key,value in spec['page_data'].items():
                        # Indexed IPCsPage.PageData property (V17 typelib), not an app macro.
                        p._oleobj_.Invoke(p._oleobj_.GetIDsOfNames('PageData'),0,4,0,definitions.index(key),value)
                if spec.get('page_header'):
                    self._verify_document(doc,target)
                    from .header_fields import ensure
                    ensure(doc.Drawing,self.cfg.path(spec['page_header']))
                    if not p.LoadPageHeader(str(self.cfg.path(spec['page_header']))):raise BridgeError('NATIVE_HEADER_FAILED','Vendor did not load the explicit page header.')
                    self._verify_document(doc,target)
                for text in spec.get('texts',[]):
                    t=p.Texts.AddXYZ(round(text['x_mm']*1000),round(text['y_mm']*1000),0,text['value'])
                    font=text.get('font','Arial')
                    if font not in available_fonts:raise BridgeError('FONT_UNAVAILABLE','Requested font is not available in the V17 font catalogue.',details={'font':font})
                    t.Font.Height=round(text.get('height_mm',3)*10);t.Font.Bold=text.get('bold',False);t.Font.Name=font
                    t.Color=0;t.Rotation=text.get('rotation',0)
                    if 'max_chars' in text:t.FieldWidth=text['max_chars'];t.WrapText=True
                if plan.get('schema')=='pcs-electrical-intent-1':
                    p.PageFunction=spec.get('page_function',0)
                    p.RefDesLocation=spec.get('ref_des_location','');p.RefDesFunction=spec.get('ref_des_function','')
                page_objects[spec.get('id',str(page_index+1))]=p
                for s in spec.get('symbols',[]):
                    progress('symbol-start',page=page_index+1,symbol=s['id'])
                    lib=self._load_library(doc,self.cfg.path(s['file']))
                    obj=p.Symbols.Add(lib);obj.SetPosition(round(s['x_mm']*1000),round(s['y_mm']*1000),0)
                    if 'catalog_state' in s.get('component_binding',{}):obj.State=s['component_binding']['catalog_state']
                    contact=s.get('component_binding',{}).get('contact_semantics')
                    if contact and int(obj.SymbolType1)!=contact['expected_symbol_type']:
                        raise BridgeError('CONTACT_SEMANTICS_MISMATCH','Actual native NC/NO kind differs from the source-specific contact correction.')
                    if plan.get('schema')=='pcs-electrical-intent-1' and int(obj.SymbolType1)==10:
                        raise BridgeError('CAPABILITY_BLOCKED','Semantic signal portals must be declared through via_reference, separately from physical devices.')
                    obj.SymbolTexts.NameText.Value=s['name']
                    if s.get('device_id') in groups:obj.ComponentGroupNo=groups[s['device_id']]
                    if 'type' in s:obj.SymbolTexts.TypeText.Value=s['type']
                    if 'article' in s:obj.SymbolTexts.ArticleText.Value=s['article']
                    if s.get('pin_names'):
                        connections=items(obj.Connections,2048)
                        if len(connections)!=len(s['pin_names']):raise BridgeError('PIN_MAP_MISMATCH','Catalog pin data count differs from native symbol pins.',details={'native':len(connections),'catalog':len(s['pin_names'])})
                        # V17 manual p.994: PINDATA is assigned by original numeric
                        # connection designations, not collection/creation order.
                        numeric=[str(c.PinName).strip() for c in connections]
                        if 'library_pin_names' in s.get('component_binding',{}) and numeric!=s['component_binding']['library_pin_names']:
                            raise BridgeError('PIN_MAP_AMBIGUOUS','Native FILE view pin order differs from the source-bound library evidence.')
                        correction=s.get('component_binding',{}).get('pin_assignment')
                        if correction:
                            from .catalog_corrections import pin_assignment
                            expected=pin_assignment(s['article'],s['component_binding']['symbol_index'],hashlib.sha256(self.cfg.path(s['file']).read_bytes()).hexdigest())
                            if correction!=expected or numeric!=correction['original_names']:raise BridgeError('PIN_MAP_AMBIGUOUS','Versioned pin correction does not match the native library.')
                            import pythoncom
                            observed=[[round((x-base)/1000,3) for x,base in zip(invoke_out(c,'GetPosition',[pythoncom.VT_I4]*3)[:2],(round(s['x_mm']*1000),round(s['y_mm']*1000)))] for c in connections]
                            if observed!=correction['original_positions_mm']:raise BridgeError('PIN_MAP_AMBIGUOUS','Native pin positions differ from the evidenced correction.')
                            connections=[connections[i] for i in correction['catalog_to_native_index']]
                            applied_corrections.append({'symbol':s['id'],'rule':correction['rule'],'original_positions_mm':observed,'source':correction['source']})
                        elif all(x.isdigit() for x in numeric) and len(set(numeric))==len(numeric):
                            connections=sorted(connections,key=lambda c:int(c.PinName))
                        elif all(x.isdigit() for x in numeric):
                            raise BridgeError('PIN_MAP_AMBIGUOUS','Duplicate numeric library designations require an evidenced versioned correction.')
                        for connection,name in zip(connections,s['pin_names']):connection.PinName=name
                        metadata=s.get('component_binding',{}).get('pin_metadata')
                        if metadata:
                            for connection,pin_spec in zip(connections,metadata):
                                connection.ConnectionTexts.FunctionText.Value=pin_spec['function']
                    if 'rotation' in s:obj.Rotation=s['rotation']
                    if s.get('name_text'):
                        from .text_layout import apply
                        original_name=str(obj.FullName);apply(obj.SymbolTexts.NameText,s['name_text'])
                        if str(obj.FullName)!=original_name:raise BridgeError('READBACK_MISMATCH','Name layout altered electrical identity.')
                    symbols[s['id']]=obj
                    placed[s['id']]=obj;placed_specs[s['id']]=s
                for line in spec.get('lines',[]):
                    obj=p.Lines.Add();obj.IsElectrical=line.get('electrical',False)
                    for x,y in line['points_mm']:obj.AddPointXYZ(round(x*1000),round(y*1000),0)
                created.append({'symbols':len(symbols),'lines':len(spec.get('lines',[]))})
                progress('page-created',page=page_index+1)
            if plan.get('schema')=='pcs-electrical-intent-1':
                routes=[];native_pins={};pin_pages={}
                import pythoncom
                for sid,symbol in placed.items():
                    page_id=next(p['id'] for p in plan['pages'] if any(s['id']==sid for s in p.get('symbols',[])))
                    for i,c in enumerate(items(symbol.Connections,2048)):
                        if c.IsElectrical:
                            native_pins[(sid,i)]=tuple(invoke_out(c,'GetPosition',[pythoncom.VT_I4]*3));pin_pages[(sid,i)]=page_id
                for connection_index,connection in enumerate(plan.get('connections',[])):
                    if connection_index%20==0:progress('electrical-routes',connection_index=connection_index,total=len(plan.get('connections',[])))
                    endpoints=[];endpoint_keys=[];pages_for_connection=[]
                    for role in ('from','to'):
                        endpoint=connection[role];sid=endpoint['symbol_id'];symbol_spec=placed_specs[sid]
                        pin=next(x for x in symbol_spec['pins'] if x['id']==endpoint['pin_id'])
                        symbol=placed[sid]
                        if pin['index']>=symbol.Connections.Count:raise BridgeError('PIN_MAP_MISMATCH','Intent pin index does not exist on native symbol.')
                        native_pin=symbol.Connections.Item(pin['index'])
                        if not native_pin.IsElectrical:raise BridgeError('CAPABILITY_BLOCKED','Requested endpoint is not a native electrical pin.')
                        if 'expected_name' in pin and str(native_pin.PinName)!=pin['expected_name']:raise BridgeError('PIN_MAP_MISMATCH','Native pin name differs from reviewed intent.')
                        import pythoncom
                        endpoints.append(tuple(invoke_out(native_pin,'GetPosition',[pythoncom.VT_I4]*3)))
                        endpoint_keys.append((sid,pin['index']))
                        pages_for_connection.append(next(p['id'] for p in plan['pages'] if any(s['id']==sid for s in p.get('symbols',[]))))
                    if pages_for_connection[0]!=pages_for_connection[1]:
                        reference=connection.get('via_reference')
                        if not reference:raise BridgeError('CAPABILITY_BLOCKED','An explicit verified terminal/signal route is required across pages.')
                        if any(int(placed[connection[side]['symbol_id']].SymbolType1)!=11 for side in ('from','to')):
                            raise BridgeError('CAPABILITY_BLOCKED','Cross-page authoring is verified only between native terminal symbols.')
                        lib=self._load_library(doc,self.cfg.path(reference['file']))
                        for i,side in enumerate(('from','to')):
                            p=page_objects[pages_for_connection[i]];signal=p.Symbols.Add(lib)
                            if int(signal.SymbolType1)!=10 or int(signal.Connections.Count)!=1:raise BridgeError('CAPABILITY_BLOCKED','Expected the verified one-port native signal symbol.')
                            signal.SymbolTexts.NameText.Value=reference['signal_name'];signal.WithReference=True
                            signal.SetPosition(*(round(x*1000) for x in reference[side+'_mm']),0)
                            if reference.get(side+'_name_text'):
                                from .text_layout import apply
                                apply(signal.SymbolTexts.NameText,reference[side+'_name_text'])
                            pin=signal.Connections.Item(0)
                            if not pin.IsElectrical:raise BridgeError('CAPABILITY_BLOCKED','Signal port must be electrical.')
                            key=('_signal_'+connection['id']+'_'+side,0)
                            position=tuple(invoke_out(pin,'GetPosition',[pythoncom.VT_I4]*3))
                            native_pins[key]=position;pin_pages[key]=pages_for_connection[i]
                            points=[endpoints[i],*[(round(x*1000),round(y*1000),0) for x,y in reference.get(side+'_via_mm',[])],position]
                            routes.append({'id':connection['id']+'_'+side,'connection_id':connection['id'],'page':pages_for_connection[i],'net_id':connection['net_id'],
                                           'points':points,'endpoints':[endpoint_keys[i],key]})
                        continue
                    points=[endpoints[0],*[(round(x*1000),round(y*1000),0) for x,y in connection.get('via_mm',[])],endpoints[1]]
                    routes.append({'id':connection['id'],'page':pages_for_connection[0],'net_id':connection['net_id'],'points':points,'endpoints':endpoint_keys})
                from .routing import validate_routes
                # Pins on other pages do not participate in a same-page geometric intersection.
                for page_id in page_objects:
                    issues=validate_routes([r for r in routes if r['page']==page_id],{k:v for k,v in native_pins.items() if pin_pages[k]==page_id},plan.get('crossovers',[]))
                    if issues:raise BridgeError('CAPABILITY_BLOCKED','Routing requires unverified junction/crossover or would touch an undeclared pin.',details={'issues':issues})
                for route in routes:
                    wire=page_objects[route['page']].Lines.Add();wire.IsElectrical=True
                    for point in route['points']:wire.AddPointXYZ(*point)
            for page in page_objects.values():
                page.JoinConnectionsToCrossingLines();page.CreateJoins()
            progress('save')
            doc.SaveAs(str(target))
        finally:doc.Close(False,'')
        if not target.is_file() or target.stat().st_size==0:raise BridgeError('SAVE_FAILED','Native target was not created.')
        semantic=plan.get('schema')=='pcs-electrical-intent-1'
        progress('reopen-capture')
        result=self.capture(target) if semantic else self.inspect(target,True)
        progress('captured')
        expected_lines={p.get('id',str(i+1)):len(p.get('lines',[])) for i,p in enumerate(plan['pages'])}
        from .signals import portals,wire_count
        occurrences=portals(plan) if semantic else []
        if semantic:
            for page_id in expected_lines:expected_lines[page_id]+=wire_count(plan,page_id)
        def lines_match(read,spec,index):
            if spec.get('graphics_verification')=='native-stroke-union-1':
                from .graphics import compare_strokes
                check=compare_strokes(spec,read);read['graphics_validation']=check
                expected_electrical=wire_count(plan,spec['id']) if semantic else 0
                return check['status']=='PASS' and sum(x['electrical'] for x in read['lines'])==expected_electrical
            return read['line_count']==expected_lines[spec.get('id',str(index+1))]
        if len(result['pages'])!=len(plan['pages']) or any(r['symbol_count']!=len(s.get('symbols',[]))+sum(x['page']==s.get('id') for x in occurrences) or not lines_match(r,s,i) for i,(r,s) in enumerate(zip(result['pages'],plan['pages']))):
            raise BridgeError('READBACK_MISMATCH','Reopened native entity counts differ from the plan.',details={'readback':result})
        for page,spec in zip(result['pages'],plan['pages']):
            if any(page.get('page_data',{}).get(k)!=v for k,v in spec.get('page_data',{}).items()):
                raise BridgeError('READBACK_MISMATCH','Native page data changed after reopening.')
            if spec.get('page_header') and not page.get('page_header_library'):
                raise BridgeError('READBACK_MISMATCH','Native page header is absent after reopening.')
            for text in spec.get('texts',[]):
                matches=[t for t in page.get('texts',[]) if t['value']==text['value'] and t['position_mm'][:2]==[round(text['x_mm']*1000)/1000,round(text['y_mm']*1000)/1000]]
                if len(matches)!=1 or matches[0]['height_mm']!=round(text.get('height_mm',3)*10)/10:
                    raise BridgeError('READBACK_MISMATCH','Native text value/position/height differs after reopening.',details={'text':text['id']})
                if matches[0]['font']!=text.get('font','Arial'):raise BridgeError('READBACK_MISMATCH','Native font fell back after saving.',details={'text':text['id'],'actual_font':matches[0]['font']})
            for symbol in spec.get('symbols',[]):
                expected=[round(symbol['x_mm']*1000)/1000,round(symbol['y_mm']*1000)/1000]
                candidates=[s for s in page['symbols'] if s['name']==symbol['name'] and s['position_mm'][:2]==expected]
                if len(candidates)!=1:raise BridgeError('READBACK_MISMATCH','Reopened symbol identity/position differs from the plan.',details={'symbol':symbol['id']})
                actual=candidates[0]
                if symbol.get('name_text'):
                    from .text_layout import matches
                    if not matches(symbol['name_text'],actual['name_text_layout']):raise BridgeError('READBACK_MISMATCH','Native symbol name layout changed after reopening.')
                for field in ('type','article'):
                    if field in symbol and actual[field]!=symbol[field]:raise BridgeError('READBACK_MISMATCH','Reopened component metadata differs from plan.',details={'field':field,'symbol':symbol['id']})
                if symbol.get('pin_names') and sorted(c['name'] for c in actual['pins'])!=sorted(symbol['pin_names']):
                    raise BridgeError('READBACK_MISMATCH','Reopened pin names differ from catalog mapping.',details={'symbol':symbol['id']})
                binding=symbol.get('component_binding',{})
                if binding.get('contact_semantics') and actual['symbol_type']!=binding['contact_semantics']['expected_symbol_type']:
                    raise BridgeError('READBACK_MISMATCH','Correct NC/NO contact kind did not persist after reopening.')
                if 'catalog_state' in binding and actual['state']!=binding['catalog_state']:raise BridgeError('READBACK_MISMATCH','Catalog symbol state did not persist.')
                if binding.get('pin_metadata'):
                    for native_index,metadata in zip(binding['catalog_native_pin_order'],binding['pin_metadata']):
                        pin=actual['pins'][native_index]
                        if (pin['name'],pin['function'])!=(metadata['name'],metadata['function']):raise BridgeError('READBACK_MISMATCH','FILE pin name/function changed after reopening.',details={'symbol':symbol['id'],'pin':native_index})
        result.update({'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'created':created,
                       'reopened':True,'electrical_connectivity_verified':False,'applied_catalog_corrections':applied_corrections})
        if any(any(ord(c)>127 for c in text['value']) for page in plan['pages'] for text in page.get('texts',[])):
            result['text_rendering']={'status':'PARTIAL','reason':'Unicode text is stored natively, but non-Latin glyph rendering is not verified for the configured V17 font catalogue.'}
        if semantic:
            from .topology import compare_intent
            result['topology_validation']=compare_intent(plan,result)
            result['topology_validation']['native_read_this_call']=True
            result['electrical_connectivity_verified']=result['topology_validation']['native_connectivity_verified']
        elif any(l.get('electrical',False) for p in plan['pages'] for l in p.get('lines',[])):
            result['topology_validation']={'status':'PARTIAL','native_connectivity_verified':False,'reason':'Legacy electrical lines have no declared pin-pair intent.'}
        artifact=target.parent/'native-readback.json'
        artifact.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
        result['readback_artifact']={'file':str(artifact),'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest()}
        progress('complete')
        return result

    def lists(self,path):
        import pythoncom
        doc=self._open(path)
        try:
            return self._lists_document(doc,path)
        finally:doc.Close(False,'')

    def _lists_document(self,doc,path,symbol_cache=None):
        self._verify_document(doc,path)
        result={};symbol_cache={} if symbol_cache is None else symbol_cache
        for label,method,types in [('components','CreateComponentList',[0]),('parts','CreatePartList',[0]),('terminals','CreateTerminalList',[4,0,9,5]),('cables','CreateCableList',[0,2,5])]:
            try:listing=getattr(doc.Drawing.Lists,method)('')
            except Exception as e:
                result[label]={'status':'FAIL','error':str(e),'hresult':getattr(e,'hresult',None)};continue
            rows=[]
            for row in items(listing,50000):
                data=[]
                for dtype in types:
                    pair=row._oleobj_.InvokeTypes(row._oleobj_.GetIDsOfNames('GetDataSymbol'),0,1,(24,0),
                                                 ((3,1),(3,1),(9|16384,2),(3|16384,2)),dtype,0)
                    symbol,index=pair
                    if symbol:
                        import win32com.client.dynamic
                        symbol=win32com.client.dynamic.Dispatch(symbol)
                        key=int(symbol.Handle)
                        if key not in symbol_cache:symbol_cache[key]=symbol_row(symbol)
                        data.append({'datatype':dtype,'symbol':symbol_cache[key],'pin_index':index})
                    else:data.append({'datatype':dtype,'symbol':None,'pin_index':index})
                rows.append(data)
            result[label]={'status':'PASS','count':len(rows),'rows':rows}
        return {'lists':result,'tier':'native-generated-lists','file':str(path)}

    def list_file(self,source,format_file,target,list_type):
        """V17 IPCsLists.ListToFile; observed vendor format files supply field IDs."""
        if target.exists():raise BridgeError('EXISTS','Native list target exists.')
        target.parent.mkdir(parents=True,exist_ok=True)
        doc=self._open(source)
        try:
            doc.Activate()
            if list_type==2:doc.Drawing.Lists.CreatePartList('')
            doc.Drawing.Lists.ListToFile(str(target),int(list_type),str(format_file),'')
        finally:doc.Close(False,'')
        if not target.is_file():raise BridgeError('NATIVE_EXPORT_FAILED','ListToFile did not create its output.')
        return {'file':str(target),'bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'tier':'native-ListToFile'}

    def edit(self,source,edits,target,intent=None):
        import shutil,pythoncom
        started=time.monotonic()
        target.parent.mkdir(parents=True,exist_ok=True)
        def progress(stage,**extra):
            with (target.parent/'edit-progress.jsonl').open('a',encoding='utf8') as stream:
                stream.write(json.dumps({'stage':stage,'elapsed_seconds':round(time.monotonic()-started,3),**extra})+'\n')
        progress('connect')
        self.connect();self.cfg.writable()
        if target.exists():raise BridgeError('EXISTS','Edit target exists; overwrite is refused.')
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
        target.chmod(0o600) # New task-owned output must be writable; frozen inputs remain read-only.
        doc=self._open(target)
        source_digest=hashlib.sha256(source.read_bytes()).hexdigest()
        try:
            progress('capture-before')
            before=self._inventory(doc,target,True)
            frozen_symbols={s['handle']:s for p in before['pages'] for s in p['symbols']}
            before['native_lists']=self._lists_document(doc,target,frozen_symbols)['lists'];before['capture_scope']='single-open-document'
            from .topology import compare_intent,relation_signature,relational_edges,edited_intent
            if intent:
                check=compare_intent(intent,before)
                if check['status']!='PASS':raise BridgeError('CAPABILITY_BLOCKED','Source topology does not satisfy the supplied reviewed intent.',details=check)
            progress('source-verified')
            native_edges,_,_=relational_edges(before)
            page_symbols={}
            for edit in edits:
                page=doc.Drawing.Pages.Item(edit['page']-1)
                if 'page_title' in edit:page.Title=edit['page_title']
                if 'symbol' not in edit:continue
                if edit['page'] not in page_symbols:
                    page_symbols[edit['page']]=[(str(s.FullName),s) for s in items(page.Symbols,5000)]
                matches=[s for name,s in page_symbols[edit['page']] if name==edit['symbol']]
                if len(matches)!=1:raise BridgeError('AMBIGUOUS_SYMBOL','Edit needs exactly one matching symbol on its page.',details={'matches':len(matches)})
                s=matches[0]
                if 'name' in edit and sum(x['name']==edit['symbol'] for p in before['pages'] for x in p['symbols'])!=1:
                    raise BridgeError('CAPABILITY_BLOCKED','Renaming a multi-representation device requires a verified group/reference update, which is not implemented.')
                if 'x_mm' in edit or 'rotation' in edit:
                    pins=[tuple(invoke_out(c,'GetPosition',[pythoncom.VT_I4]*3)) for c in items(s.Connections,2048)]
                    segments=[]
                    for line in items(page.Lines,10000):
                        if line.IsElectrical:
                            points=[tuple(invoke_out(pt,'GetPosition',[pythoncom.VT_I4]*3)) for pt in items(line.Points,1000)]
                            segments.extend(zip(points,points[1:]))
                    from .routing import on_segment
                    connected=any(a[0]==s.Handle or b[0]==s.Handle for a,b in native_edges) or any(on_segment(pin,a,b) for pin in pins for a,b in segments)
                    if connected:raise BridgeError('CONNECTED_MOVE_REFUSED','Moving or rotating this symbol requires a verified rewiring plan; native connections are preserved.')
                    if 'x_mm' in edit:s.SetPosition(round(edit['x_mm']*1000),round(edit['y_mm']*1000),0)
                    if 'rotation' in edit:s.Rotation=edit['rotation']
                if 'name' in edit:
                    s.SymbolTexts.NameText.Value=edit['name'];page_symbols.pop(edit['page'],None)
                if 'type' in edit:s.SymbolTexts.TypeText.Value=edit['type']
                if 'article' in edit:s.SymbolTexts.ArticleText.Value=edit['article']
                if 'name_text' in edit:
                    from .text_layout import apply
                    original_name=str(s.FullName);original_value=str(s.SymbolTexts.NameText.Value)
                    apply(s.SymbolTexts.NameText,edit['name_text'])
                    if str(s.FullName)!=original_name or str(s.SymbolTexts.NameText.Value)!=original_value:
                        raise BridgeError('READBACK_MISMATCH','Display-only text formatting changed the electrical object name.')
            # V17 COM property puts do not consistently mark an existing document dirty.
            doc.Saved=False
            progress('save',edits=len(edits))
            doc.SaveAs(str(target))
        finally:doc.Close(False,'')
        progress('capture-after')
        readback=self.capture(target)
        display_scope_verified=False
        if all(set(e)<={'page','symbol','name_text','reference_text'} and ('name_text' in e or 'reference_text' in e) for e in edits):
            from .text_layout import verify_scope
            display_scope_verified=verify_scope(before,readback,edits)
        from .topology import relation_signature
        old_edges,old_issues=relation_signature(before);new_edges,new_issues=relation_signature(readback)
        if old_edges!=new_edges:raise BridgeError('READBACK_MISMATCH','Observed native connection relations changed during edit.')
        name_text_checks=[]
        for change in edits:
            page=readback['pages'][change['page']-1]
            if 'page_title' in change and page['title']!=change['page_title']:
                raise BridgeError('READBACK_MISMATCH','Reopened page title differs from edit.')
            if 'symbol' in change:
                names=[s for s in page['symbols'] if s['name']==change.get('name',change['symbol'])]
                if len(names)!=1:raise BridgeError('READBACK_MISMATCH','Reopened symbol name differs from edit.')
                for field in ('type','article'):
                    if field in change and names[0][field]!=change[field]:raise BridgeError('READBACK_MISMATCH','Reopened symbol text differs from edit.')
                if 'x_mm' in change and names[0]['position_mm'][:2]!=[round(change['x_mm']*1000)/1000,round(change['y_mm']*1000)/1000]:raise BridgeError('READBACK_MISMATCH','Reopened symbol coordinates differ from edit.')
                if 'rotation' in change and names[0]['rotation']!=change['rotation']:raise BridgeError('READBACK_MISMATCH','Reopened symbol rotation differs from edit.')
                if 'name_text' in change:
                    from .text_layout import matches
                    if not matches(change['name_text'],names[0]['name_text_layout']):raise BridgeError('READBACK_MISMATCH','Reopened name-text position/rotation/height differs from reviewed display edit.')
                    name_text_checks.append({'page':change['page'],'symbol':change['symbol'],'status':'PASS','actual':names[0]['name_text_layout']})
        if hashlib.sha256(source.read_bytes()).hexdigest()!=source_digest:raise BridgeError('STALE_SOURCE','Frozen source changed during editing.')
        if intent:
            from .topology import compare_intent,edited_intent
            topology=compare_intent(edited_intent(intent,edits),readback);topology['native_read_this_call']=True
        else:topology={'status':'PARTIAL','native_connectivity_verified':False,'reason':'No reviewed electrical intent supplied; only observed native relation equality was checked.'}
        progress('complete')
        return {'readback':readback,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'source_sha256':source_digest,'reopened':True,'tier':'native-COM-edit',
                'topology_validation':topology,'name_text_readback':name_text_checks,'display_scope_verified':display_scope_verified,'observed_relations_preserved':not old_issues and not new_issues,
                'observed_relation_coverage_issues':old_issues+new_issues}

    def clone(self,source,target):
        import shutil
        self.connect();self.cfg.writable()
        if target.exists():raise BridgeError('EXISTS','Native copy already exists.')
        target.parent.mkdir(parents=True,exist_ok=True)
        # V17 Documents.Add does not consistently honor the target name for
        # STD sources. Open only a writable task copy, then save it natively.
        shutil.copyfile(source,target);target.chmod(0o600)
        doc=self._open(target)
        try:
            doc.Saved=False;doc.SaveAs(str(target))
        finally:doc.Close(False,'')
        return {'readback':self.inspect(target,True),'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'reopened':True,'tier':'native-template-copy'}

    def pdf(self,source,folder):
        """ELMAN V17 pp.1375-1377: FILESAVEAS .PDF command file, direct EXE launch."""
        import win32api,win32event,win32job
        deadline=time.monotonic()+self.cfg.timeout-3
        evidence=selected(self.cfg);self.cfg.writable()
        expected_pages=len(self.inspect(source,False)['pages'])
        self.disconnect()
        if not folder.is_dir() or any(folder.iterdir()):raise BridgeError('OUTPUT_NOT_EMPTY','PDF export needs its job-owned empty directory.')
        import os,tempfile,shutil
        # V17 FILESAVEAS parses its output token literally: quoted output directories
        # lead to the vendor PDF error dialog. Use task-owned ASCII/no-space staging.
        from .environment import pdf_scratch_parent
        scratch_parent,scratch_policy=pdf_scratch_parent(self.cfg.runtime)
        required_bytes=(expected_pages*12+64)*1024*1024
        if shutil.disk_usage(scratch_parent).free<required_bytes:raise BridgeError('DISK_SPACE','Insufficient ASCII scratch capacity for native PDF font embedding.',details={'required_bytes':required_bytes})
        scratch=Path(tempfile.mkdtemp(prefix='pcschematic-pdf-',dir=scratch_parent))
        staged=scratch/'project.pro';shutil.copy2(source,staged)
        output=scratch/'pdf';output.mkdir()
        command=scratch/'export.cmd'
        body=f'FILESAVEAS .PDF {staged} {output}\r\n'
        command.write_bytes(body.encode('ascii'))
        shutil.copy2(command,folder/'export.cmd')
        result={}
        try:
            self.mutex=win32event.CreateMutex(None,True,'Local\\EngiAxis-PCSCHEMATIC-native-owner')
            if win32api.GetLastError()==183:
                self.mutex.Close();self.mutex=None;raise BridgeError('BUSY','Another bridge owns the native instance.')
            if cad_processes():raise BridgeError('INSTANCE_CONFLICT','An existing native process is preserved.')
            self.job=win32job.CreateJobObject(None,'');info=win32job.QueryInformationJobObject(self.job,win32job.JobObjectExtendedLimitInformation)
            info['BasicLimitInformation']['LimitFlags']=win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            win32job.SetInformationJobObject(self.job,win32job.JobObjectExtendedLimitInformation,info)
            si=subprocess.STARTUPINFO();si.dwFlags|=subprocess.STARTF_USESHOWWINDOW;si.wShowWindow=0
            self.process=subprocess.Popen([str(self.cfg.executable),str(command)],cwd=self.cfg.executable.parent,startupinfo=si,env=vendor_environment(evidence['bits'],self.cfg.runtime))
            win32job.AssignProcessToJobObject(self.job,int(self.process._handle))
            target=output/'project.pdf'
            while time.monotonic()<deadline:
                if target.is_file():
                    try:
                        with target.open('rb') as stream:
                            header=stream.read(8);stream.seek(max(0,target.stat().st_size-1024));tail=stream.read()
                    except PermissionError:
                        time.sleep(.25);continue
                    if header.startswith(b'%PDF-') and tail.rstrip().endswith(b'%%EOF'):
                        from pypdf import PdfReader
                        with target.open('rb') as stream:actual_pages=len(PdfReader(stream,strict=True).pages)
                        if actual_pages!=expected_pages:raise BridgeError('PDF_PAGE_MISMATCH','Native PDF page count differs from its source project.',details={'expected':expected_pages,'actual':actual_pages})
                        delivered=folder/'project.pdf';shutil.copyfile(target,delivered)
                        with delivered.open('rb') as stream:checksum=hashlib.file_digest(stream,'sha256').hexdigest()
                        result.update(status='PASS',file=str(delivered),bytes=delivered.stat().st_size,sha256=checksum,pages=actual_pages,
                                      page_count_verified=True,tier='native-FILESAVEAS-PDF',scratch_required_bytes=required_bytes,scratch_parent_policy=scratch_policy)
                        return result
                if self.process.poll() is not None:break
                time.sleep(.25)
            raise BridgeError('PDF_EXPORT_BLOCKED','Vendor FILESAVEAS batch did not produce a complete PDF. No preview is reported as a native export.',details={'command_file':str(command),'vendor_exit':self.process.poll(),'status':'BLOCKED'})
        finally:
            self.disconnect()
            cleaned=False
            try:
                resolved=local_path(scratch,exists=True)
                if resolved.parent!=scratch_parent or not resolved.name.startswith('pcschematic-pdf-'):raise ValueError('Scratch ownership check failed.')
                def writable_remove(function,path,exc):
                    Path(path).chmod(0o600);function(path)
                shutil.rmtree(resolved,onerror=writable_remove);cleaned=True
            except Exception as e:result['scratch_cleanup_diagnostic']=str(e)
            result['scratch_cleaned']=cleaned
            (folder/'scratch-cleanup.json').write_text(json.dumps({'scratch':str(scratch),'policy':scratch_policy,'cleaned':cleaned,'diagnostic':result.get('scratch_cleanup_diagnostic')},ensure_ascii=False,indent=2),'utf8')
