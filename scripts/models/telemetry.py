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
        for field in ('thread_id','conversation_id','request_id','session_id'):
            if e.get(field): receipt['request_id']=e[field]
        if isinstance(e.get('model'),str): receipt['reported_model']=e['model']
        models=e.get('modelUsage')
        # Claude names models as keys; with several, the answering model is unknown.
        if isinstance(models,dict) and len(models)==1: receipt['reported_model']=next(iter(models))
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
