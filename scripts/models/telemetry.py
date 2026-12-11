"""Keep provider-reported metadata separate from requested settings and cache hits."""
import json
from datetime import datetime, timezone

def parse_receipt(provider, stdout):
    events=[]
    for line in stdout.splitlines():
        try: events.append(json.loads(line))
        except ValueError: pass
    if provider=='agy':
        events=[json.loads(stdout)]
    receipt={'usage':{},'reported_model':None,'request_id':None}
    for e in events:
        if not isinstance(e,dict): continue
        for field in ('thread_id','conversation_id','request_id'):
            if e.get(field): receipt['request_id']=e[field]
        if isinstance(e.get('model'),str): receipt['reported_model']=e['model']
        usage=e.get('usage')
        if isinstance(usage,dict): receipt['usage']=usage
    return receipt

def register(lib,key,role,payload,receipt,hit):
    refs=set()
    def walk(obj):
        if isinstance(obj,dict):
            for k,v in obj.items():
                if k in ('id','anchor','topic') and isinstance(v,str): refs.add(v)
                elif isinstance(v,(dict,list)): walk(v)
        elif isinstance(obj,list):
            for v in obj: walk(v)
    walk(payload)
    lib.audit('model_call',dict(utc=datetime.now(timezone.utc).isoformat(),key=key,role=role,
              route=lib.routes[role],refs=sorted(refs),cache_hit=hit,**receipt))

def report(lib):
    lines=['# 模型與用量紀錄','','每列是一個實際請求；共用批次只計一次。空白表示服務未回報。快取命中不新增模型用量。','',
           '| 時間（UTC） | 階段 | 涵蓋來源／主題 | 請求模型／強度 | 服務回報模型 | Token 明細 | 請求識別 |',
           '|---|---|---|---|---|---|---|']
    totals={}
    hits=0
    for (data,) in lib.db.execute("select data from audit where kind='model_call' order by seq"):
        row=json.loads(data)
        if row['cache_hit']:
            hits+=1
            continue
        key=(row['role'],row['route'][1])
        count,counters,unknown=totals.setdefault(key,[0,{},0])
        totals[key][0]+=1
        if not row['usage']: totals[key][2]+=1
        for name,value in row['usage'].items():
            if type(value) is int: counters[name]=counters.get(name,0)+value
        refs='、'.join(row['refs'])
        usage=json.dumps(row['usage'],ensure_ascii=False) if row['usage'] else '未回報'
        lines.append('| '+' | '.join([row['utc'][:19],row['role']+('（失敗）' if row.get('status')=='failed' else ''),refs,' / '.join(row['route']),row['reported_model'] or '未回報',usage,row['request_id'] or '未回報'])+' |')
    summary=['','## 各階段累計','','相同請求的快取與推理子計數可能已包含於輸入或輸出；保留供應商欄位，避免重複加總。','','| 階段 | 模型 | 請求數 | Token 明細加總 | 未回報用量的請求 |','|---|---|---:|---|---:|']
    for (role,model),(count,counters,unknown) in totals.items():
        summary.append(f'| {role} | {model} | {count} | {json.dumps(counters)} | {unknown} |')
    summary+=['',f'本紀錄另有 {hits} 次快取命中。未留存回執的舊執行或中斷請求無法回推用量。']
    return '\n'.join(lines+summary)+'\n'
