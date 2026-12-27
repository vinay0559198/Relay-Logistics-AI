"""Read-only tracking. Each n8n execution can read one shipment, then answer once."""
from pathlib import Path
from freight import enrich
from planning import followup
from conversation import zone
from conversation import TOPICS, INSTRUCTIONS, context, normalize, detect, answer, stamp
from contextlib import closing
import demo_data
import http.client, json, re, secrets, sqlite3, threading, time
BASE=Path(__file__).resolve().parent
DB=demo_data.database
USE_N8N=False
USE_LLM=False
FLOW=json.loads((BASE/'relay-workflow.json').read_text())
WEBHOOK='/webhook/'+next(n['parameters']['path'] for n in FLOW['nodes'] if n['type'].endswith('.webhook'))
class Issue(Exception):pass

def local(port,path,data=None,timeout=5,headers=None):
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=timeout)
    try:
        c.request("POST" if data is not None else "GET",path,json.dumps(data) if data is not None else None,
                  {"Content-Type":"application/json",**(headers or {})})
        r=c.getresponse()
        if r.status!=200:raise RuntimeError(r.status)
        return json.loads(r.read(512000))
    finally:c.close()

def lookup(code):
    if not isinstance(code,str) or not re.fullmatch('[0-9]{8}',code):raise Issue('Use an eight-digit tracking code.')
    database=DB() if callable(DB) else DB
    with closing(sqlite3.connect(database.as_uri()+'?mode=ro',uri=True,timeout=3)) as db:
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        row=db.execute('SELECT code,origin,destination FROM orders WHERE code=?',(code,)).fetchone()
        if not row:return None
        notes=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='tracking_notes'").fetchone()
        sql=('SELECT e.status,e.city,e.eta,e.at,n.note FROM events e LEFT JOIN tracking_notes n ON n.event_id=e.id WHERE e.code=? ORDER BY e.id DESC'
             if notes else 'SELECT status,city,eta,at FROM events WHERE code=? ORDER BY id DESC')
        history=[dict(item) for item in db.execute(sql,(code,))]
        for item in history:item['local_time']=stamp(item)
        return enrich(db,dict(row,history=history),zone)

pending={}
mutex=threading.Lock()
def callback(step,payload):
    token=str(payload.get('job',''))
    execution=str(payload.get('execution',''))
    with mutex:
        job=pending.get(token)
        if not job or not execution or job['until']<time.monotonic() or job['next']!=step:
            raise Issue('Expired request.')
        if step=='verify':
            job.update(execution=execution,next='lookup')
            return dict(job=token)
        if job.get('execution')!=execution:raise Issue('Invalid request.')
        job['next']=None
    if step=='lookup':
        order=lookup(job['code'])
        with mutex:job.update(order=order,next=job['channel'])
        return dict(job=token,voice=job['channel']=='voice')
    if step not in ('message','voice'):raise Issue('Invalid channel.')
    order=job['order']
    job['result']=dict(reply=answer(order,job['intent'],step=='voice'))
    if step=='message' and order:
        job['result']['shipment']=order
        if isinstance(job['intent'],tuple):job['result']['topics']=job['intent'][0]
    return dict(complete=True)

def automate(code,intent,channel):
    if channel not in ('message','voice'):raise Issue('Invalid channel.')
    token=secrets.token_urlsafe(32)
    job=dict(code=code,intent=intent,channel=channel,next='verify',until=time.monotonic()+8)
    with mutex:pending[token]=job
    try:
        if USE_N8N:
            res=local(5678,WEBHOOK,dict(job=token),8)
        else:
            # Exercise exactly the same one-time callback sequence without a workflow server.
            payload=dict(job=token,execution=secrets.token_hex(12))
            callback('verify',payload)
            callback('lookup',payload)
            res=callback(channel,payload)
        if res.get('complete')!=True:raise RuntimeError()
        return job['result']
    except Exception:raise Issue('Tracking is temporarily unavailable. Please try again in a moment.')
    finally:
        with mutex:pending.pop(token,None)
model={'state':'disabled','classified':0}
def classify(s,previous=''):
    if not USE_LLM:return []
    try:
        body={"model":"qwen3.5:4b","stream":False,"think":False,"keep_alive":"10m",
              "format":{"type":"array","minItems":1,"maxItems":10,"items":{"type":"string","enum":TOPICS}},
              "options":{"temperature":0,"num_predict":80,"num_ctx":2048},
              "messages":[{"role":"system","content":INSTRUCTIONS},
                          {"role":"user","content":json.dumps({"previous":previous[:240],"question":s[:480]})}]}
        out=json.loads(local(11434,'/api/chat',body,3)['message']['content'])
        if not isinstance(out,list) or not out or any(t not in TOPICS for t in out):raise ValueError()
        model.update(state='ready',classified=model['classified']+1)
        return out
    except Exception:
        model['state']='offline'
        return []

def dialogue(turns,channel='voice'):
    if not isinstance(turns,list) or len(turns)>24 or any(not isinstance(t,str) or not t.strip() or len(t)>480 for t in turns):
        raise Issue('Please send a short tracking question.')
    voice=channel=='voice'
    ask='Please say your eight-digit tracking code, one digit at a time.' if voice else 'What’s your eight-digit tracking code?'
    if not turns:return dict(reply=ask)
    last=normalize(turns[-1])
    code,partial,q,previous=context(turns)
    if re.fullmatch(r'(?:okay |ok |great |no )?(?:goodbye|bye|hang up|stop|that.s all|thanks|thank you|thank you so much|thanks a lot)(?: relay| bye)?',last):
        return dict(reply='Thanks for calling Relay. Goodbye.' if voice else 'You’re welcome! I’m here if you need another update.')
    if re.fullmatch(r'(?:hi|hello|hey|good morning|good evening)(?: relay)?',last):
        return dict(reply='Hi! '+('What would you like to know about your shipment?' if code else ask))
    edit=re.search(r'\b(?:cancel|reschedule|create|place an order|book|accept|modify|reroute|edit|change|update (?:my|the) (?:address|order|delivery date))\b',last)
    move=re.search(r'\b(?:move|push back|bring forward|postpone|set|shift) (?:my |the |this )?(?:delivery|drop.?off|arrival|date|eta|it|package|shipment)\b.*\b(?:to|for|until|by|earlier|later|tomorrow)\b',last)
    if (edit or move) and not re.search(r'\b(?:has|did|was|why|when)\b.*\b(?:change|cancel|move)\b',last):
        return dict(reply='I can only check shipment status. Please contact your seller for order requests.')
    if not code:
        if partial:
            return dict(reply='Please give me one eight-digit code at a time.' if partial=='ambiguous' else
                        'I only caught part of that. Could you say all eight digits together?' if voice else
                        'That looks like a partial code. Please send all eight digits.')
        return dict(reply=('I can check that for you. ' if q else '')+ask)
    if not q:topics=['verified']
    else:
        q=followup(q,previous)
        guesses=classify(q,previous)
        if previous and (re.search(r'\b(repeat|say that again|one more time)\b',q) or guesses==['repeat']):
            q=previous
            guesses=classify(q)
        topics=detect(q,guesses,previous)
        if q in ('why','why is that','what caused it','how come') and re.search('delay|late|status|stuck',previous):
            topics=['delay']
    try:return automate(code,(topics,q),channel)
    except Issue as ex:return dict(reply=str(ex))
