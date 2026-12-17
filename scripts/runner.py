import http.client
import json
import re
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

PLAN = None
LOCK = threading.Lock()


def field(data, path):
    for key in path.split("."):
        data = data[int(key)] if isinstance(data, list) else data[key]
    return data


def run(origin, values):
    target = urlsplit(origin)
    secrets = list(values.values())
    results = []

    def expand(value):
        if isinstance(value, dict):
            return {k: expand(v) for k, v in value.items()}
        if isinstance(value, list):
            return [expand(v) for v in value]
        if isinstance(value, str):
            return re.sub(r'\$\{(\w+)\}', lambda m: str(values[m[1]]), value)
        return value

    for step in PLAN["steps"]:
        start = time.monotonic()
        result = dict(state="Failed", request="", response="", detail="")
        connection = None
        try:
            s = expand(step)
            body = json.dumps(s["json"]) if "json" in s else None
            headers = {"Host": target.netloc, "Accept-Encoding": "identity"}
            if body is not None:
                headers.update({"Content-Type": "application/json", "Content-Length": str(len(body))})
            elif s["method"] in ("POST", "PUT", "PATCH"):
                headers["Content-Length"] = "0"
            headers.update(s.get("headers", {}))
            if any(k.lower() in ("host", "content-length", "transfer-encoding")
                   for k in s.get("headers", {})):
                raise ValueError("Reserved HTTP header")
            result["request"] = (f'{s["method"]} {s["path"]} HTTP/1.1\n' +
                                 "".join(f"{k}: {v}\n" for k, v in headers.items()) +
                                 "\n" + (body or ""))
            client = http.client.HTTPSConnection if target.scheme == "https" else http.client.HTTPConnection
            connection = client(target.netloc, timeout=15)
            connection.request(s["method"], s["path"], body, headers)
            r = connection.getresponse()
            raw = r.read(1048577)
            result["response"] = (f"HTTP/{r.version / 10:.1f} {r.status} {r.reason}\n" +
                                  "".join(f"{k}: {v}\n" for k, v in r.getheaders()) +
                                  "\n" + raw[:1048576].decode("utf8", "replace"))
            if len(raw) > 1048576:
                raise ValueError("Response truncated at 1 MiB")
            if r.status != s["status"]:
                raise ValueError(f'Expected HTTP {s["status"]}, received {r.status}')
            if s.get("save") or s.get("equals"):
                data = json.loads(raw)
                for path, expected in s.get("equals", {}).items():
                    if field(data, path) != expected:
                        raise ValueError(f"{path} expected {expected!r}")
                saved = {k: field(data, p) for k, p in s.get("save", {}).items()}
                values.update(saved)
                secrets.extend(str(v) for k, v in saved.items() if re.search("token|secret|password|key", k))
            result.update(state="Passed", detail=f"HTTP {r.status}")
        except Exception as exc:
            if isinstance(exc, KeyError) and not result["request"]:
                result["state"] = "Skipped"
            result["detail"] = f"{type(exc).__name__} {exc}"
        finally:
            if connection:
                connection.close()
        result["ms"] = round((time.monotonic() - start) * 1000)
        results.append(result)
    for row in results:
        for key in ("request", "response", "detail"):
            for secret in sorted(set(secrets), key=len, reverse=True):
                if secret:
                    row[key] = row[key].replace(secret, "[hidden]")
            row[key] = re.sub(r'(?im)^((?:authorization|cookie|set-cookie|x-api-key):).*',
                              r'\1 [hidden]', row[key])
    return results


class Inspector(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, mime="application/json", status=200):
        body = data.encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; connect-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != HOST:
            return self.send_error(403)
        if self.path == "/":
            return self.reply(PAGE, "text/html")
        if self.path == "/plan":
            return self.reply(json.dumps(PLAN))
        if PLAN["origin"] == "demo":
            item = {"id": "A17", "name": "Field notebook", "stock": 12}
            if self.path == "/items":
                return self.reply(json.dumps({"items": [item]}))
            if self.path == "/items/A17":
                return self.reply(json.dumps(item))
            if self.path == "/items/missing":
                return self.reply(json.dumps({"error": "Unknown item"}), status=404)
        self.send_error(404)

    def do_POST(self):
        if (self.path != "/run" or self.headers.get("Host") != HOST or
                self.headers.get("Origin") != LOCAL or self.headers.get("X-Run") != "1"):
            return self.send_error(403)
        if not LOCK.acquire(False):
            return self.send_error(409)
        try:
            env = {}
            file = Path(__file__).with_name(".env")
            if file.exists():
                for line in file.read_text(encoding="utf8").splitlines():
                    key, _, value = line.partition("=")
                    if key.strip() in PLAN["env"]:
                        env[key.strip()] = value.strip()
            missing = [k for k in PLAN["env"] if not env.get(k)]
            if missing:
                return self.reply(json.dumps({"error": "Fill in .env and retry — " + ", ".join(missing)}))
            origin = LOCAL if PLAN["origin"] == "demo" else PLAN["origin"]
            self.reply(json.dumps(run(origin, env)))
        finally:
            LOCK.release()


PAGE = r"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>API rehearsal</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#202925;background:#f5f5ef;font:15px/1.5 system-ui}
main{max-width:1200px;margin:auto;padding:5vw 4vw}header,summary{display:flex;align-items:center;gap:16px}
header{justify-content:space-between;margin-bottom:36px}h1{font:normal clamp(28px,4vw,48px)/1.2 Georgia;margin:6px 0}
code,pre,small{font:14px/1.6 ui-monospace,monospace;overflow-wrap:anywhere}
button{font:600 15px system-ui;background:#105943;color:white;border:0;border-radius:5px;padding:13px 22px;cursor:pointer;white-space:nowrap}
button:disabled{opacity:.65}#message{margin:14px 0;color:#495751}
details{border-top:1px solid #bac2b9}summary{cursor:pointer;padding:19px 6px;flex-wrap:wrap}
summary:hover,details[open]{background:#fff}summary:after{content:"+";font:20px monospace}details[open] summary:after{content:"−"}
b{font-weight:600}summary code{color:#116454;flex:1}small{color:#56675e}
.Passed{color:#066246}.Failed{color:#b1371a}.Skipped{color:#915a08}
section{display:grid;grid-template-columns:1fr 1fr;background:#192521;color:#eff7ed;gap:1px}
article{padding:18px;min-width:0;border-left:1px solid #40544a}article small{color:#95e2bd}
pre{white-space:pre-wrap;max-height:56vh;overflow:auto}p{margin:0;padding:0 12px 14px;overflow-wrap:anywhere}
@media(max-width:680px){section{display:block}summary code{flex-basis:100%;order:2}header{align-items:start;flex-direction:column}}
</style>
<main><header><div><small id="target"></small><h1></h1></div><button disabled>Run flow</button></header>
<div id="message" role="status"></div><div id="list"></div></main>
<script>
const button=document.querySelector('button'), message=document.querySelector('#message'), list=document.querySelector('#list')
function add(parent,tag,value=''){
 const el=document.createElement(tag);el.textContent=value;parent.append(el);return el
}
async function init(){
 const plan=await (await fetch('/plan')).json()
 document.querySelector('h1').textContent=plan.title
 document.querySelector('#target').textContent=plan.origin==='demo'?'Local demo · Inventory API':plan.origin
 function render(rows=[]){
  list.replaceChildren()
  plan.steps.forEach((s,i)=>{
   const r=rows[i], d=add(list,'details'), title=add(d,'summary')
   add(title,'small',String(i+1).padStart(2,'0'))
   add(title,'b',s.name);add(title,'code',s.method+' '+s.path)
   add(title,'small',r?r.ms+' ms':'Expect '+s.status)
   add(title,'b',r?r.state:'Ready').className=r?.state||''
   add(d,'p','Expected HTTP '+s.status+(s.equals?' · '+JSON.stringify(s.equals):'')+(r?' — '+r.detail:''))
   const grid=add(d,'section')
   for(const [label,value] of [['Request',r?r.request:JSON.stringify(s,null,2)],['Response',r?r.response:'Run flow to inspect the response']]){
    const col=add(grid,'article');add(col,'small',label);add(col,'pre',value||'No exchange')
   }
   d.open=i===(rows.some(x=>x.state!=='Passed')?rows.findIndex(x=>x.state!=='Passed'):0)
  })
 }
 render();button.disabled=false
 message.textContent=plan.steps.length+' scenarios in order'+(plan.env.length?' · Set '+plan.env.join(', ')+' in .env':'')
 button.onclick=async()=>{
  button.disabled=true;message.textContent='Running in order…';render()
  try{
   const response=await fetch('/run',{method:'POST',headers:{'X-Run':'1'}})
   if(!response.ok)throw Error('Runner returned HTTP '+response.status)
   const rows=await response.json()
   if(rows.error)throw Error(rows.error)
   render(rows);message.textContent=['Passed','Failed','Skipped'].map(k=>rows.filter(x=>x.state===k).length+' '+k.toLowerCase()).join('  /  ')
   button.textContent='Run again'
  }catch(e){message.textContent=e.message}finally{button.disabled=false}
 }
}
init()
</script></html>"""

if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Inspector) as server:
        HOST = f"127.0.0.1:{server.server_port}"
        LOCAL = "http://" + HOST
        print(LOCAL, flush=True)
        webbrowser.open(LOCAL)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
