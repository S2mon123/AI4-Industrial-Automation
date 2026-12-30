"""Read-only, parameterized queries against verified private snapshots of the configured MDB."""
import configparser,hashlib,json,os,re,shutil,subprocess,uuid
from pathlib import Path
from .config import local_path
from .discovery import selected
from .environment import vendor_environment
from .errors import BridgeError

class ComponentDatabase:
    def __init__(self,cfg):self.cfg=cfg;self.snapshot=None;self.metadata=None;self.symbol_index=None

    def prepare(self):
        if self.snapshot:
            if hashlib.sha256(self.snapshot.read_bytes()).hexdigest()!=self.metadata['source_sha256']:raise BridgeError('STALE_SOURCE','Database snapshot changed.')
            return self.snapshot,self.metadata
        selected(self.cfg);root=self.cfg.executable.parent
        ini=local_path(root/'PCSCAD.INI',exists=True);raw=ini.read_bytes()
        config=configparser.ConfigParser(interpolation=None,strict=False)
        config.read_string(raw.decode('utf16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'))
        section=config['Database']
        name=Path(section['DatabaseFile'])
        source=local_path(name if name.is_absolute() else root/'DATABASE'/name,exists=True)
        if (root/'DATABASE').resolve() not in source.parents or source.suffix.lower()!='.mdb':
            raise BridgeError('DATABASE_PATH_REFUSED','Configured MDB must be inside the selected installation DATABASE directory.')
        if source.stat().st_size>256_000_000:raise BridgeError('RESOURCE_LIMIT','MDB exceeds the private snapshot limit.')
        digest=hashlib.sha256(source.read_bytes()).hexdigest()
        folder=self.cfg.runtime/'database-snapshots'/digest;folder.mkdir(parents=True,exist_ok=True)
        target=folder/'components.mdb'
        if not target.exists():
            temp=folder/(uuid.uuid4().hex+'.mdb');shutil.copy2(source,temp)
            if hashlib.sha256(temp.read_bytes()).hexdigest()!=digest:raise BridgeError('STALE_SOURCE','Database changed while creating snapshot.')
            temp.replace(target)
        if hashlib.sha256(target.read_bytes()).hexdigest()!=digest:raise BridgeError('STALE_SOURCE','Cached database snapshot differs from source digest.')
        self.snapshot=target
        self.metadata={'source':str(source),'source_sha256':digest,'table':section.get('DBTable','Components'),
                       'article_field':section.get('ArticleField','EANNUMBER'),'type_field':section.get('TypeField','TYPE'),
                       'symbol_field':section.get('SymbolField','PCSTYPE'),'layout_symbol_field':section.get('MecSymbField','MECTYPE'),
                       'pin_data_field':section.get('PinNameField','PINDATA'),'description_field':section.get('DescriptionField','UKDESCRIPT'),
                       'snapshot':str(target),'tier':'read-only-vendor-database-snapshot','source_writable':False}
        return target,self.metadata

    def call(self,action,**arguments):
        path,meta=self.prepare()
        request={'database':str(path),'table':meta['table'],'action':action,**arguments}
        if action=='search':
            if type(arguments.get('limit')) is not int or not 1<=arguments['limit']<=100:raise BridgeError('INVALID_ARGUMENT','Search limit must be 1-100.')
            if arguments.get('match') not in ('exact','contains'):raise BridgeError('INVALID_ARGUMENT','Search match must be exact or contains.')
            if not isinstance(arguments.get('value'),str) or not 1<=len(arguments['value'])<=160:raise BridgeError('INVALID_ARGUMENT','Search value must be 1-160 characters.')
        folder=self.cfg.runtime/'database-requests';folder.mkdir(exist_ok=True)
        filename=folder/(uuid.uuid4().hex+'.json');filename.write_text(json.dumps(request,ensure_ascii=False),'utf8')
        helper=Path(__file__).with_name('database_query.ps1')
        exe=Path(os.environ['SystemRoot'])/'SysWOW64/WindowsPowerShell/v1.0/powershell.exe'
        try:
            result=subprocess.run([str(exe),'-NoProfile','-NonInteractive','-File',str(helper),'-RequestFile',str(filename)],
                                  capture_output=True,text=True,encoding='utf8',env=vendor_environment(32,self.cfg.runtime),timeout=self.cfg.timeout,
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except subprocess.TimeoutExpired as e:raise BridgeError('DATABASE_TIMEOUT','Read-only database query timed out.',retryable=True) from e
        try:data=json.loads(result.stdout.lstrip('\ufeff'))
        except ValueError as e:raise BridgeError('DATABASE_PROTOCOL','Database reader did not return structured output.',details={'exit':result.returncode,'stderr':result.stderr[-2000:]}) from e
        if not data.get('ok'):raise BridgeError('DATABASE_QUERY_FAILED',data.get('error',{}).get('message','Database query failed.'))
        data.pop('ok',None)
        if 'columns' in data:data['columns'].sort(key=lambda col:col['position'])
        return {**data,'provenance':meta}

    def schema(self):return self.call('schema')

    def search(self,field,value,match='exact',limit=20,columns=None):
        _,meta=self.prepare()
        columns=columns or [meta['article_field'],meta['type_field'],meta['description_field'],meta['symbol_field'],meta['layout_symbol_field'],meta['pin_data_field'],'MANUFACTUR','APPROVED','OBSOLETE']
        return self.call('search',field=field,value=value,match=match,limit=limit,columns=columns)

    def component(self,article,symbol_index=0,symbol_file=None):
        path,meta=self.prepare()
        if type(symbol_index) is not int or not 0<=symbol_index<=63:raise BridgeError('INVALID_ARGUMENT','Symbol index must be 0-63.')
        result=self.search(meta['article_field'],article,limit=2)
        if len(result['rows'])!=1 or result['has_more']:raise BridgeError('COMPONENT_NOT_UNIQUE','Article must match exactly one database record.',details={'matches':len(result['rows'])})
        row=result['rows'][0]
        raw_symbols=row.get(meta['symbol_field']) or '';raw_pins=row.get(meta['pin_data_field']) or ''
        macro_sources=[];pin_metadata=None;macro_primary=False;catalog_state=None;definitions=None;macro_views=None;macro_alternatives=None
        if raw_symbols.upper().startswith('FILE='):
            if article=='6940408100312':
                from .plc_views import load
                macro_views,macro_alternatives,macro_sources,all_definitions=load(raw_symbols,raw_pins,self.cfg.executable.parent/'DATABASE')
                if {x['sha256'] for x in macro_sources}!={'681a58baccc96191a488331c00cec5ab5d7b5d55fd0d619d67616cfbd867fbd4','27bc2924fb4e239f170a0eda812510904ee08327a34c7ec75319bd48da173be9'}:
                    raise BridgeError('CATALOG_MACRO_UNSUPPORTED','CPU FILE source differs from the reviewed V17 electrical-view profile.')
                if symbol_index==2:raise BridgeError('CATALOG_MACRO_UNSUPPORTED','The communication view is not part of the verified electrical I/O profile.')
                if symbol_index>=len(macro_views):raise BridgeError('SYMBOL_NOT_FOUND','FILE view index does not exist.')
                selected=macro_views[symbol_index];pin_metadata=selected['pin_metadata'];catalog_state=selected['state']
                symbols=[v['symbol'] for v in macro_views];definitions=[v['definition'] for v in macro_views]
                pins=[','.join(x['name'] for x in v['pin_metadata']) for v in macro_views];macro_primary=True
            else:
                from .catalog_macro import literal_view
                selected_name,pin_metadata,macro_sources,all_definitions,catalog_state=literal_view(raw_symbols,raw_pins,self.cfg.executable.parent/'DATABASE',symbol_index)
                definitions=[];symbols=[]
                for definition in all_definitions.split(';'):
                    match=re.fullmatch(r'([A-Za-z0-9_-]+)(?:§(\d{1,2}))?',definition.strip())
                    if not match:break
                    definitions.append(definition.strip());symbols.append(match[1])
                pins=['']*len(symbols);pins[symbol_index]=','.join(x['name'] for x in pin_metadata);macro_primary=True
        else:
            from .catalog_macro import repeated_symbols
            symbols,pins=repeated_symbols(raw_symbols,raw_pins)
        from .catalog_corrections import contact_corrections
        replacements=contact_corrections(article,meta['source_sha256'],raw_symbols,raw_pins)
        if symbol_index>=len(symbols) or not symbols[symbol_index].strip():raise BridgeError('SYMBOL_NOT_FOUND','Record does not define this symbol index.')
        name=symbols[symbol_index].strip()
        if name.startswith('#') or any(c in name for c in ('\\','/',':','§')):
            raise BridgeError('SYMBOL_MAPPING_UNSUPPORTED','This record uses a generated symbol, explicit path or variant which needs its own versioned mapping.',details={'symbol':name})
        expected=(name if name.lower().endswith('.sym') else name+'.sym').casefold()
        library=self.cfg.executable.parent/'SYMBOL'
        if self.symbol_index is None:
            self.symbol_index={}
            for f in library.rglob('*'):
                if f.is_file() and f.suffix.casefold()=='.sym':self.symbol_index.setdefault(f.name.casefold(),[]).append(f)
        matches=self.symbol_index.get(expected,[])
        if symbol_file is not None:
            if not isinstance(symbol_file,str) or ':' in symbol_file or Path(symbol_file).is_absolute() or '..' in Path(symbol_file).parts:
                raise BridgeError('PATH_REFUSED','Symbol selection must name one matching path relative to the selected vendor SYMBOL directory.')
            chosen=[f for f in matches if str(f.relative_to(library)).replace('\\','/').casefold()==symbol_file.replace('\\','/').casefold()]
            if len(chosen)!=1:raise BridgeError('SYMBOL_NOT_UNIQUE','Explicit symbol choice is not one of the actual catalog basename candidates.')
            symbol=local_path(chosen[0],exists=True)
        else:
            if len(matches)!=1:raise BridgeError('SYMBOL_NOT_UNIQUE','Symbol basename must resolve uniquely in the selected library; select an explicit candidate.',details={'symbol':name,'matches':[str(f.relative_to(library)) for f in matches]})
            symbol=local_path(matches[0],exists=True)
        pin_names=[name.strip() for name in pins[symbol_index].split(',')] if symbol_index<len(pins) and pins[symbol_index] else []
        inventory=[]
        for i,spec in enumerate(symbols):
            basename=(spec if spec.lower().endswith('.sym') else spec+'.sym').casefold()
            found=self.symbol_index.get(basename,[]) if not any(c in spec for c in ('\\','/',':','§','#')) else []
            item={'index':i,'definition':spec,'pin_names':pins[i].split(',') if i<len(pins) and pins[i] else [],'mapping':'UNRESOLVED'}
            if len(found)==1:
                item.update(file=str(found[0]),sha256=hashlib.sha256(found[0].read_bytes()).hexdigest(),mapping='RESOLVED')
            elif i==symbol_index and symbol_file is not None:
                item.update(file=str(symbol),sha256=hashlib.sha256(symbol.read_bytes()).hexdigest(),mapping='RESOLVED',selection='explicit-catalog-candidate')
            inventory.append(item)
        binding={'article':article,'database_sha256':meta['source_sha256'],'symbol_index':symbol_index,'symbol_inventory':inventory,
                 'record_sha256':hashlib.sha256(json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf8')).hexdigest()}
        if macro_primary:binding.update(macro_sources=macro_sources,primary_macro_view=True,pin_metadata=pin_metadata,full_definition_sha256=hashlib.sha256(all_definitions.encode('utf8')).hexdigest())
        if macro_primary:
            from .offline import TOKEN
            from .symbol_text import decode_symbol
            symbol_text,symbol_decoding=decode_symbol(symbol.read_bytes())
            original=[]
            for line in symbol_text.splitlines():
                if line.startswith('.PinName '):original.append(TOKEN.findall(line)[1].strip('"\''))
            details={'article':article,'symbol_index':symbol_index,'symbol':str(symbol),'original_pin_names':original,'library_pin_count':len(original),'catalog_pin_count':len(pin_metadata)}
            if len(original)!=len(pin_metadata):
                raise BridgeError('CATALOG_MACRO_UNSUPPORTED','FILE library pin count differs from the actual catalog PIN section; no unmatched ports were discarded.',details=details)
            if not all(x.isdigit() for x in original) or len(set(original))!=len(original):
                raise BridgeError('CATALOG_MACRO_UNSUPPORTED','FILE pin mapping requires unique original numeric library designations.',details=details)
            binding.update(macro_view_index=symbol_index,primary_macro_view=symbol_index==0,literal_prefix_definitions=definitions,
                           library_pin_names=original,catalog_native_pin_order=sorted(range(len(original)),key=lambda i:int(original[i])),
                           macro_coverage='PARTIAL: literal electrical views only; alternative and communication views are not implemented')
            if catalog_state is not None:binding['catalog_state']=catalog_state
            if macro_views is not None:
                binding.update(macro_alternative_groups=macro_alternatives,macro_selected_view=macro_views[symbol_index],
                    macro_coverage='PARTIAL: reviewed V17 electrical reference/power/individual and bank I/O views; communication view excluded')
        from .catalog_corrections import pin_assignment
        correction=pin_assignment(article,symbol_index,hashlib.sha256(symbol.read_bytes()).hexdigest())
        if correction:binding['pin_assignment']=correction
        if symbol_file is not None:binding['library_selection']=str(symbol.relative_to(library)).replace('\\','/')
        corrections=[]
        for index,rule in replacements.items():
            item=inventory[index]
            if item.get('sha256')!=rule['original_sha256'] or item['pin_names']!=rule['pin_names']:
                raise BridgeError('CATALOG_CORRECTION_REVIEW','Original overload contact symbol differs from reviewed evidence.')
            replacement=local_path(library/rule['replacement_relative'],exists=True)
            if hashlib.sha256(replacement.read_bytes()).hexdigest()!=rule['replacement_sha256']:
                raise BridgeError('CATALOG_CORRECTION_REVIEW','Correct NC/NO native library symbol differs from reviewed source.')
            item.update(original_file=item['file'],original_sha256=item['sha256'],file=str(replacement),sha256=rule['replacement_sha256'],correction_rule=rule['rule'])
            corrections.append(rule)
            if symbol_index==index:
                symbol=replacement;binding['contact_semantics']=rule
        if corrections:binding['contact_corrections']=corrections
        return {'record':row,'provenance':meta,'symbol_index':symbol_index,'symbol_count':len(symbols),'binding':binding,
                'symbol_file':str(symbol),'symbol_sha256':hashlib.sha256(symbol.read_bytes()).hexdigest(),'pin_names':pin_names,
                'limitations':['Catalog record is from this V17 local snapshot; current availability and application suitability are not certified.']}
