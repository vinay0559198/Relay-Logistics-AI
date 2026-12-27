"""Bridge for the tracking agent. Only the authenticated chat handler is tunneled."""
import http.client, json, sys, threading, signal, time
import os, secrets, shutil, subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL="qwen3.5:4b"
class Bridge:
    def __init__(self):
        self.key=secrets.token_urlsafe(36)
        self.url=''
        self.cloud=None
        self.turns=0
        self.last_turn=None
        self.port=None

    def start_tunnel(self):
        # Do not publish the dashboard or the Ollama listener.
        self.cloud=subprocess.Popen(["cloudflared","tunnel","--no-autoupdate",
            "--protocol","http2","--url",f"http://127.0.0.1:{self.port}"],stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL)
        url=None
        for line in self.cloud.stdout:
            match=re.search(r"https://[a-z0-9-]+\.trycloudflare\.com",line)
            if match: url=match[0]
            if "Registered tunnel connection" in line and url:
                self.url=url+"/v1"
                self.tunnel_status="Connected"
                print("Temporary voice endpoint connected.",flush=True)
            if "ERR" in line and not self.url:
                self.tunnel_status="Reconnecting"
        self.tunnel_status="Offline"
        self.url=""

    def close(self):
        if self.cloud and self.cloud.poll() is None:
            self.cloud.terminate()
            try:self.cloud.wait(timeout=3)
            except subprocess.TimeoutExpired:self.cloud.kill()

brain=Bridge()
class VoiceOnly(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_GET(self): self.send_error(404)
    def do_POST(self):
        if self.path!="/v1/chat/completions":
            return self.send_error(404)
        if not secrets.compare_digest(self.headers.get("Authorization","").encode(),("Bearer "+brain.key).encode()):
            return self.send_error(401)
        try:
            self.connection.settimeout(12)
            size=int(self.headers.get("Content-Length","0"))
            if size<1 or size>96000: return self.send_error(413)
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict): raise ValueError()
            reply=brain.complete(data.get("messages"))
            base={"id":"chatcmpl-"+secrets.token_hex(10),"created":int(time.time()),"model":MODEL}
            if data.get("stream"):
                parts=[]
                for payload,finish in [({"role":"assistant","content":reply},None),({},"stop")]:
                    obj=dict(base,object="chat.completion.chunk",choices=[dict(index=0,delta=payload,finish_reason=finish)])
                    parts.append("data: "+json.dumps(obj)+"\n\n")
                body=("".join(parts)+"data: [DONE]\n\n").encode()
                mime="text/event-stream"
            else:
                body=json.dumps(dict(base,object="chat.completion",choices=[dict(index=0,
                    message={"role":"assistant","content":reply},finish_reason="stop")])).encode()
                mime="application/json"
            self.send_response(200)
            self.send_header("Content-Type",mime)
            self.send_header("Cache-Control","no-store, no-transform")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (ValueError,TypeError): self.send_error(400)
        except (BrokenPipeError,ConnectionResetError): pass
        except Exception: self.send_error(503)

ORIGIN = 'http://127.0.0.1:8792'
def complete(messages):
    if not isinstance(messages,list) or len(messages)>100: raise ValueError()
    turns = [m['content'].strip()[:480] for m in messages if isinstance(m,dict)
             and m.get('role')=='user' and isinstance(m.get('content'),str) and m['content'].strip()]
    c=http.client.HTTPConnection("127.0.0.1",8791,timeout=12)
    try:
        c.request("POST","/dialogue",json.dumps({"turns":turns[-24:]}),{"Content-Type":"application/json","X-Relay-Link":"tracking"})
        r=c.getresponse()
        if r.status!=200:raise RuntimeError()
        result=json.loads(r.read())
        brain.turns+=1
        brain.last_turn=time.time()
        return result["reply"]
    except Exception:
        return "The tracking desk is temporarily unavailable. Please try your code on the tracking page in a moment."
    finally:c.close()

class Setup(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def send(self,value,mime='application/json'):
        b=value.encode()
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; base-uri 'none'; style-src 'unsafe-inline'")
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if 'http://'+self.headers.get('Host','')!=ORIGIN:return self.send_error(403)
        if self.path=='/health':
            return self.send(json.dumps(dict(tunnel=bool(brain.url),verified=bool(brain.turns and brain.url),turns=brain.turns)))
        if self.path=='/setup.js':
            return self.send("""document.querySelector('button').onclick=async()=>{
            const r=await fetch('/token',{method:'POST',headers:{'X-Relay-Setup':'1'}});
            if(!r.ok)throw Error();
            await navigator.clipboard.writeText((await r.json()).key);
            document.querySelector('output').textContent='Copied to clipboard. Clear after pasting in Bolna.';
            }""",'text/javascript')
        if self.path!='/':return self.send_error(404)
        self.send("""<!doctype html><meta charset=utf-8><title>Relay · Voice connection</title>
        <style>body{margin:10vh auto;max-width:650px;padding:24px;font:17px/1.55 system-ui;color:#232527}
        input,button{box-sizing:border-box;width:100%;padding:16px;margin:10px 0;font:inherit;border-radius:12px;border:1px solid #ccc}button{background:#252626;color:white;cursor:pointer}</style>
        <strong>RELAY &nbsp; / &nbsp; LOCAL SETUP</strong><h1>Connect the tracking agent</h1>
        <p>Use Bolna’s custom OpenAI-compatible provider. Enter <b>relay-tracking</b> for the model and <b>qwen</b> for the family.
        Replace the URL and API key together after each restart.</p>
        <label>Endpoint URL<input readonly value='"""+brain.url+"""'></label>
        <button>Copy temporary model token</button><output></output>
        <p>Use the token only in Bolna’s model settings. Verify by sending a tracking code in the agent’s text chat. Reload the customer page after a successful test.</p>
        <script src="/setup.js"></script>""",'text/html')
    def do_POST(self):
        if self.path!='/token' or 'http://'+self.headers.get('Host','')!=ORIGIN or self.headers.get('Origin')!=ORIGIN or self.headers.get('X-Relay-Setup')!='1' or not brain.url:return self.send_error(403)
        self.send(json.dumps({'key':brain.key}))

if __name__=="__main__":
    if not shutil.which('cloudflared'):sys.exit('The optional voice bridge needs cloudflared on PATH.')
    for name in ('BOLNA_API_KEY','BOLNA_WIDGET_KEY','BOLNA_AGENT_ID'):os.environ.pop(name,None)
    print('Local voice setup at http://127.0.0.1:8792/  (Ctrl+C to stop)',flush=True)
    setup=ThreadingHTTPServer(('127.0.0.1',8792),Setup)
    chat=ThreadingHTTPServer(('127.0.0.1',0),VoiceOnly)
    brain.port=chat.server_port
    brain.complete=complete
    def stop(*args):raise SystemExit()
    for sig in (signal.SIGTERM,signal.SIGHUP):signal.signal(sig,stop)
    try:
        threading.Thread(target=chat.serve_forever,daemon=True).start()
        threading.Thread(target=brain.start_tunnel,daemon=True).start()
        setup.serve_forever()
    finally:brain.close()
