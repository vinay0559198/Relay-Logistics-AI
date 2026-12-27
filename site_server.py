"""Local status page and internal n8n and Bolna callbacks."""
import argparse, http.client
from pathlib import Path
import demo_data
import json, re, threading, time, os
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from collections import deque
import orders as o
ROOT=o.BASE
PORT=8790
VOICE=False
settings=dict(agent='',key='',phone='',connected=False,credit=False)

def bolna(path):
    client=http.client.HTTPSConnection("api.bolna.ai",timeout=12)
    try:
        client.request("GET",path,headers={"Authorization":"Bearer "+os.environ["BOLNA_API_KEY"]})
        response=client.getresponse()
        if response.status!=200:raise RuntimeError("Could not verify account")
        return json.loads(response.read(4000000))
    finally:
        client.close()

def phone(data,agent):
    if not agent:return ''
    matches=[r['phone_number'] for r in data if r.get('agent_id')==agent and r.get('active',True) and r.get('status','active') not in ('inactive','expired','disabled') and re.fullmatch(r'\+1[2-9]\d{2}[2-9]\d{6}',r.get('phone_number') or '')]
    return sorted(matches)[0] if matches else ''
def check_provider():
    agent=os.environ['BOLNA_AGENT_ID']
    while True:
        try:
            numbers=bolna('/phone-numbers/all')
            balance=bolna('/user/me').get('wallet',0)
            settings.update(agent=agent,phone=phone(numbers,agent),credit=float(balance)>0,
                            connected=True,key=os.environ['BOLNA_WIDGET_KEY'])
        except Exception:
            settings.update(connected=False,phone='',credit=False)
        time.sleep(60)

def config():
    try:bridge=o.local(8792,'/health',timeout=1) if VOICE else {}
    except Exception:bridge={}
    online=bool(bridge.get('verified') and settings['credit'] and settings['connected'] and settings['agent'] and settings['key'].startswith('pk_'))
    return dict(agent=settings['agent'],phone=settings['phone'] if online else '',widget=settings['key'] if online else '',
                samples=demo_data.samples,online=online,tunnel=bridge.get('tunnel',False),verified=bridge.get('verified',False),
                model=o.model['state'],connected=settings['connected'],credit=settings['credit'])
calls=deque()
throttle=threading.Lock()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    @property
    def internal(self):return self.server.server_port==8791
    def send(self,data,code=200,mime='application/json'):
        b=data if isinstance(data,bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(b)))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        csp="default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self';"
        if not self.internal:csp+=" script-src 'self' https://cdn.jsdelivr.net; connect-src 'self' https://api.bolna.ai wss:; style-src 'self' 'unsafe-inline'; img-src 'self' data: https://basemap.nationalmap.gov; worker-src blob: 'self'; media-src 'self' blob:;"
        self.send_header('Content-Security-Policy',csp)
        self.end_headers()
        self.wfile.write(b)
    def allowed(self):return self.headers.get('Host')=='127.0.0.1:'+str(self.server.server_port)
    def do_GET(self):
        if not self.allowed():return self.send({},403)
        if self.internal:
            if self.path!='/':return self.send({},404)
            self.send_response(302)
            self.send_header('Location',f'http://127.0.0.1:{PORT}/')
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            return
        paths={'/':('index.html','text/html'),'/site.css':('site.css','text/css'),'/shipments.js':('shipments.js','text/javascript'),
               '/route-map.js':('route-map.js','text/javascript'),'/route-map.css':('route-map.css','text/css'),
               '/site.js':('site.js','text/javascript'),'/brand.svg':('brand.svg','image/svg+xml'),'/road.svg':('road.svg','image/svg+xml')}
        if self.path in paths:
            name,mime=paths[self.path]
            if (ROOT/name).is_file():return self.send((ROOT/name).read_bytes(),mime=mime)
        return self.send({},404)
    def do_POST(self):
        try:
            self.connection.settimeout(12)
            n=int(self.headers.get('Content-Length','0'))
            if n<1 or n>96000 or self.headers.get_content_type()!='application/json':return self.send({},400)
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict):return self.send({},400)
            if self.internal and o.USE_N8N and self.path.startswith('/n8n/') and self.headers.get('Host') in ('host.docker.internal:8791','127.0.0.1:8791') and not self.headers.get('Origin'):
                return self.send(o.callback(self.path[5:],data))
            if not self.allowed():return self.send({},403)
            if self.internal and VOICE and self.path=='/dialogue' and not self.headers.get('Origin') and self.headers.get('X-Relay-Link')=='tracking':
                return self.send(o.dialogue(data.get('turns'),'voice'))
            if self.internal:return self.send({},404)
            if self.headers.get('Origin')!='http://'+self.headers.get('Host','') or self.headers.get('X-Relay')!='1':return self.send({},403)
            if self.path=='/config':return self.send(config())
            if self.path in ('/message','/lookup'):
                with throttle:
                    while calls and calls[0]<time.monotonic()-60:calls.popleft()
                    if len(calls)>=45:raise o.Issue('Too many attempts. Please wait one minute.')
                    calls.append(time.monotonic())
                if self.path=='/message':
                    return self.send(o.dialogue(data.get('turns'),'message'))
                code=data.get('code')
                if not isinstance(code,str) or not re.fullmatch('[0-9]{8}',code):raise o.Issue('Use an eight-digit tracking code.')
                result=o.automate(code,'status','message')
                if not result.get('shipment'):raise o.Issue(result['reply'])
                return self.send(result['shipment'])
            return self.send({},404)
        except o.Issue as err:return self.send(dict(error=str(err)),422)
        except Exception:return self.send(dict(error="Could not complete the request. Refresh and try again."),500)
if __name__=='__main__':
    parser=argparse.ArgumentParser(description="Run the local Relay shipment demo.")
    parser.add_argument('--port',type=int,default=8790)
    parser.add_argument('--data',type=Path,default=demo_data.SAMPLES)
    parser.add_argument('--n8n',action='store_true',help='Use the published workflow on localhost:5678')
    parser.add_argument('--ollama',action='store_true',help='Classify questions with local qwen3.5:4b')
    parser.add_argument('--voice',action='store_true',help='Use your own Bolna account and voice bridge')
    args=parser.parse_args()
    if not 1024<=args.port<=65535 or args.port in (8791,8792):
        parser.error('Pick a port from 1024 to 65535 other than 8791 or 8792.')
    PORT=args.port
    VOICE=args.voice
    if VOICE and not all(os.getenv(k) for k in ('BOLNA_API_KEY','BOLNA_AGENT_ID','BOLNA_WIDGET_KEY')):
        parser.error('Set BOLNA_API_KEY, BOLNA_AGENT_ID and BOLNA_WIDGET_KEY before enabling calls.')
    os.umask(0o077)
    try:o.DB=demo_data.database(args.data)
    except (OSError,ValueError,KeyError,TypeError) as exc:parser.error(str(exc))
    o.USE_N8N=args.n8n
    o.USE_LLM=args.ollama
    client=ThreadingHTTPServer(('127.0.0.1',PORT),Handler)
    background=[]
    if VOICE or args.n8n:
        callbacks=ThreadingHTTPServer(('127.0.0.1',8791),Handler)
        background.append(callbacks.serve_forever)
    if VOICE:background.append(check_provider)
    if args.ollama:background.append(lambda:o.classify('When is my delivery?'))
    for fn in background:threading.Thread(target=fn,daemon=True).start()
    print(f'Open http://127.0.0.1:{PORT}/  (Ctrl+C to stop)',flush=True)
    try:client.serve_forever()
    except KeyboardInterrupt:pass
    finally:client.server_close()
