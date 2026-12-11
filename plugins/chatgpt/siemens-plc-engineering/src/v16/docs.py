"""Read installed V16 documentation indices without loading or launching TIA."""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path

ALIASES = {
    '授权': 'firewall', '权限': 'requirements', '用户组': 'adding users',
    '连接': 'connecting', '断开': 'terminating', '保存': 'saving project',
    '另存为': 'saving project', '新建': 'creating project', '设备': 'device',
    '变量': 'tags', '梯形图': 'LAD', '编译': 'compiling', '导入': 'importing',
    '导出': 'exporting', '事务': 'transaction', '异常': 'exceptions',
    '触点': 'contact', '线圈': 'coil', '自锁': 'conveyor belt', '互锁': 'LAD',
    '编辑器': 'editor', '命名空间': 'interface', '独占': 'exclusive',
}

class Documentation:
    def __init__(self, root):
        self.root = Path(root) if root else None
        self._topics = self._api = self._manifest = None

    def load(self):
        if self.root is None:
            raise RuntimeError('Configure docs_index_directory; no TIA connection is needed')
        if self._manifest is None:
            self._manifest = json.loads((self.root/'manifest.json').read_text(encoding='utf-8'))
            if self._manifest.get('version') != 16:
                raise ValueError('Documentation index is not V16')
            self._topics = json.loads((self.root/'topics.json').read_text(encoding='utf-8'))
            self._api = json.loads((self.root/'api.json').read_text(encoding='utf-8'))

    def search(self, query, kind='help', limit=8):
        self.load()
        if kind not in ('help', 'api'):
            raise ValueError('kind must be help or api')
        if not query.strip():
            raise ValueError('A query is required')
        expanded = query + ' ' + ' '.join(v for k,v in ALIASES.items() if k in query)
        terms = re.findall(r'[a-z0-9_]+', expanded.casefold())
        rows = self._topics if kind == 'help' else self._api
        ranked = []
        for row in rows:
            title = row.get('title', row.get('member','')).casefold()
            body = row['text'].casefold()
            score = sum(6*(term in title) + (term in body) for term in terms)
            if query.casefold() in title: score += 30
            if score: ranked.append((score,row))
        ranked.sort(key=lambda r: (-r[0],r[1].get('id',r[1].get('member',''))))
        results=[]
        for score,row in ranked[:max(1,min(int(limit),20))]:
            result={k:v for k,v in row.items() if k!='text'}
            result.update(score=score,excerpt=row['text'][:900])
            if kind=='api':
                result['source_sha256']=next((d['sha256'] for d in self._manifest.get('api_docs',[]) if d['file']==row['assembly_doc']),None)
            results.append(result)
        return {'version':16,'kind':kind,'query':query,'results':results,'TIA_launched':False}

    def topic(self, topic_id, offset=0, max_chars=12000):
        self.load()
        row=next((r for r in self._topics if r['id']==topic_id),None)
        if row is None: raise ValueError('Unknown topic ID; use doc_search first')
        path=(self.root/'html'/row['package'][:-4]/row['member']).resolve()
        if not path.is_relative_to(self.root.resolve()): raise ValueError('Invalid indexed path')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=row['source_sha256']:
            raise ValueError('Local help hash differs from the indexed source; rebuild index')
        start=max(0,int(offset));end=start+max(1,min(int(max_chars),24000))
        result={k:v for k,v in row.items() if k!='text'}
        result.update(version=16,text=row['text'][start:end],offset=start,
                      total_chars=len(row['text']),next_offset=end if end<len(row['text']) else None,
                      local_file=str(path),TIA_launched=False)
        return result

    def api(self, member):
        self.load()
        row=next((r for r in self._api if r['member']==member),None)
        if row is None: raise ValueError('Unknown API member; use doc_search(kind="api") first')
        return {**row,'version':16,'source_sha256':next((d['sha256'] for d in self._manifest.get('api_docs',[]) if d['file']==row['assembly_doc']),None),'TIA_launched':False}
