import csv,json

def safe(value):
    value=str(value)
    return "'"+value if value.startswith(('=','+','-','@','\t','\r')) else value

def write_lists(folder,data):
    if not folder.is_dir() or any(folder.iterdir()):raise ValueError('List export needs its job-owned empty directory.')
    (folder/'native-lists.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
    paths=[]
    for kind,listing in data['lists'].items():
        if listing.get('status')!='PASS':continue
        filename=folder/(('BOM' if kind=='parts' else kind)+'.csv')
        with filename.open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.writer(f);writer.writerow(['native_row','datatype','device','pin_index','pin_name','type','article','quantity'])
            for i,row in enumerate(listing['rows'],1):
                for d in row:
                    s=d['symbol'];index=d['pin_index'];pin=''
                    if s and 0<=index<len(s['pins']):pin=s['pins'][index]['name']
                    writer.writerow([i,d['datatype'],safe(s['name']) if s else '',index,safe(pin),safe(s['type']) if s else '',safe(s['article']) if s else '',''])
        paths.append(str(filename))
    return {'files':[str(folder/'native-lists.json'),*paths],'status':'PASS' if all(v.get('status')=='PASS' for v in data['lists'].values()) else 'PARTIAL',
            'tier':'native-list-data-to-CSV','quantity_verified':False,
            'notes':['CSV cells with spreadsheet formula prefixes are escaped; native-lists.json preserves exact values.',
                     'The native list API used here does not expose validated procurement quantities; the quantity column is empty.']}
