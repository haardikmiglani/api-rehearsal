import argparse
import os
import http.client
import json
import re
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, quote_plus, urlencode, urlsplit
from xml.etree import ElementTree

PLAN = None
LOCK = threading.Lock()


TYPES = {"null": type(None), "boolean": bool, "number": (int, float),
         "integer": int, "string": str, "array": list, "object": dict}
RESERVED = {"host", "content-length", "transfer-encoding", "connection", "proxy-authorization",
            "accept-encoding", "upgrade", "te", "trailer"}
AUTH = {"authorization", "cookie", "api-key", "x-api-key", "x-auth-token"}


def check_path(path):
    if (not isinstance(path, str) or not path.startswith("/") or path.startswith("//")
            or re.search(r"[\x00-\x20\x7f#\\]|%0[ad]", path, re.I)):
        raise ValueError("Use one relative URL path starting with / and encode spaces")


def check_headers(headers, template=False):
    if not isinstance(headers, dict) or len(headers) > 20:
        raise ValueError("Provide up to 20 HTTP headers")
    seen = set()
    for key, value in headers.items():
        name = key.lower()
        if (not re.fullmatch(r"[a-z0-9-]{1,70}", name) or name in RESERVED or name in seen
                or not isinstance(value, str) or len(value) > 2048 or re.search(r"[\x00-\x1f\x7f]", value)):
            raise ValueError("Invalid, duplicate or reserved HTTP header")
        if template and name in AUTH and not re.fullmatch(
                r"(?:[A-Za-z][A-Za-z0-9_-]*[ =])?\$\{[A-Za-z][A-Za-z0-9_]*\}", value):
            raise ValueError("Use a placeholder such as ${API_KEY}, or a token saved by an earlier step, for credentials")
        seen.add(name)


def field(data, path):
    try:
        for key in path.split("."):
            if isinstance(data, list) and key.isdecimal():
                data = data[int(key)]
            elif isinstance(data, dict):
                data = data[key]
            else:
                raise KeyError(key)
        return data
    except (KeyError, IndexError, ValueError) as exc:
        raise ValueError(f"{path} missing or wrong container type") from exc


def text(value):
    return value if isinstance(value, str) else json.dumps(value)


def equal_json(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equal_json(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equal_json(x, y) for x, y in zip(a, b))
    return a == b and isinstance(a, bool) == isinstance(b, bool)


def compare(data, step):
    for path, kind in step.get("types", {}).items():
        actual = field(data, path)
        if not isinstance(actual, TYPES[kind]) or (isinstance(actual, bool) and kind != "boolean"):
            found = next(k for k, t in TYPES.items() if isinstance(actual, t))
            raise ValueError(f"{path} expected {kind}, received {found}")
    for path, pattern in step.get("matches", {}).items():
        actual = field(data, path)
        # The value itself stays out of CI logs.
        if not isinstance(actual, str) or not re.fullmatch(pattern, actual):
            raise ValueError(f"{path} does not match {pattern}")
    for path, expected in step.get("equals", {}).items():
        actual = field(data, path)
        if not equal_json(actual, expected):
            # Keep arbitrary response strings and objects out of CI diagnostics.
            def describe(value):
                if isinstance(value, (str, list, dict)):
                    return {str: "string", list: "array", dict: "object"}[type(value)]
                return json.dumps(value)
            if isinstance(actual, (str, list, dict)) and type(actual) is type(expected):
                raise ValueError(f"{path} {describe(actual)} mismatch (inspect locally)")
            raise ValueError(f"{path} expected {describe(expected)}, received {describe(actual)}")


def capture(data, name, path):
    value = field(data, path)
    # A null or a whole object would otherwise be sent as text such as "None", and could still pass.
    if value is None or isinstance(value, (dict, list)):
        kind = next(k for k, t in TYPES.items() if isinstance(value, t))
        raise ValueError(f"{path} cannot be saved as {name}, received {kind}")
    return text(value)


def exchange(target, step, body, headers, timeout, retries, result):
    client = http.client.HTTPSConnection if target.scheme == "https" else http.client.HTTPConnection
    attempts = 1 + (retries if step["method"] in ("GET", "HEAD", "OPTIONS") else 0)
    for attempt in range(1, attempts + 1):
        result["attempts"] = attempt
        connection = client(target.netloc, timeout=timeout)
        try:
            connection.request(step["method"], step["path"], body, headers)
            response = connection.getresponse()
            if (response.status == step["status"] or response.status not in (502, 503, 504)
                    or attempt == attempts):
                return response, response.read(1048577)
        except (TimeoutError, ConnectionError, http.client.IncompleteRead):
            if attempt == attempts:
                raise
        finally:
            connection.close()
        time.sleep(0.2 * 2 ** (attempt - 1))


def run(origin, values, timeout=15, retries=0):
    values = dict(values)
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
        result = dict(attempts=0, state="Failed", request="", response="", detail="")
        try:
            s = expand(step)
            body, kind = None, None
            if "json" in s:
                body, kind = json.dumps(s["json"]), "application/json"
            elif "form" in s:
                body, kind = urlencode({k: text(v) for k, v in s["form"].items()}), "application/x-www-form-urlencoded"
            headers = {"Host": target.netloc, "Accept-Encoding": "identity"}
            if body is not None:
                headers.update({"Content-Type": kind, "Content-Length": str(len(body))})
            elif s["method"] in ("POST", "PUT", "PATCH"):
                headers["Content-Length"] = "0"
            check_path(s["path"])
            check_headers(s.get("headers", {}))
            for key, value in s.get("headers", {}).items():
                if key.lower() == "content-type":
                    headers.pop("Content-Type", None)
                headers[key] = value
            result["request"] = (f'{s["method"]} {s["path"]} HTTP/1.1\n' +
                                 "".join(f"{k}: {v}\n" for k, v in headers.items()) +
                                 "\n" + (body or ""))
            r, raw = exchange(target, s, body, headers, timeout, retries, result)
            result["response"] = (f"HTTP/{r.version / 10:.1f} {r.status} {r.reason}\n" +
                                  "".join(f"{k}: {v}\n" for k, v in r.getheaders()) +
                                  "\n" + raw[:1048576].decode("utf8", "replace"))
            if len(raw) > 1048576:
                raise ValueError("Response truncated at 1 MiB")
            if r.status != s["status"]:
                raise ValueError(f'Expected HTTP {s["status"]}, received {r.status}')
            if any(s.get(k) for k in ("save", "equals", "types", "matches")):
                data = json.loads(raw)
                compare(data, s)
                saved = {k: capture(data, k, p) for k, p in s.get("save", {}).items()}
                values.update(saved)
                secrets.extend(str(v) for k, v in saved.items() if re.search("token|secret|password|key", k))
            result.update(state="Passed", detail=f"HTTP {r.status}")
        except Exception as exc:
            if isinstance(exc, KeyError) and not result["request"]:
                result["state"] = "Skipped"
            if isinstance(exc, TimeoutError):
                result["detail"] = f"Socket timeout after {timeout:g}s ({result['attempts']} attempts)"
            elif isinstance(exc, KeyError):
                result["detail"] = f"Missing earlier capture {exc}"
            else:
                result["detail"] = f"{type(exc).__name__} {exc}"
        result["ms"] = round((time.monotonic() - start) * 1000)
        results.append(result)
    # A secret is spelled differently inside a JSON body, a form or a URL, so hide those spellings too.
    secrets += [spell(s) for s in secrets for spell in (lambda v: json.dumps(v)[1:-1], quote_plus, quote, lambda v: quote(v, safe=""))]
    for row in results:
        for key in ("request", "response", "detail"):
            for secret in sorted(set(secrets), key=len, reverse=True):
                if secret:
                    row[key] = row[key].replace(secret, "[hidden]")
            row[key] = re.sub(r'(?im)^((?:authorization|cookie|set-cookie|x-api-key|api-key|x-auth-token):).*',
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
            try:
                env = environment()
            except (ValueError, OSError) as exc:
                return self.reply(json.dumps({"error": str(exc)}))
            origin = LOCAL if PLAN["origin"] == "demo" else PLAN["origin"]
            self.reply(json.dumps(run(origin, env, OPTIONS.timeout, OPTIONS.retries)))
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
   add(d,'p','Expected HTTP '+s.status+(s.equals?' · '+JSON.stringify(s.equals):'')+(s.types?' · types '+JSON.stringify(s.types):'')+(s.matches?' · matches '+JSON.stringify(s.matches):'')+(r?' — '+r.detail:''))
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

def junit(rows, path):
    """Write results in the format CI systems show per test. Requests and responses are left out."""
    count = {state: str(sum(r["state"] == state for r in rows)) for state in ("Failed", "Skipped")}
    totals = dict(tests=str(len(rows)), failures=count["Failed"], skipped=count["Skipped"],
                  time=f'{sum(r["ms"] for r in rows) / 1000:.3f}')
    clean = lambda value: re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "?", value)
    suite = ElementTree.Element("testsuite", name=clean(PLAN["title"]), **totals)
    for step, row in zip(PLAN["steps"], rows):
        case = ElementTree.SubElement(suite, "testcase", classname=clean(PLAN["title"]), name=clean(step["name"]),
                                      time=f'{row["ms"] / 1000:.3f}')
        if row["state"] != "Passed":
            ElementTree.SubElement(case, "failure" if row["state"] == "Failed" else "skipped", message=clean(row["detail"]))
    ElementTree.ElementTree(suite).write(path, encoding="utf-8", xml_declaration=True)


def environment():
    env = {}
    file = Path(__file__).with_name(".env")
    if file.exists():
        for line in file.read_text(encoding="utf8").splitlines():
            key, _, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if key.startswith("export "):
                key = key[7:].strip()
            if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if key in PLAN["env"]:
                env[key] = value
    env.update({k: os.environ[k] for k in PLAN["env"] if k in os.environ})
    missing = [k for k in PLAN["env"] if not env.get(k)]
    if missing:
        raise ValueError("Fill in .env and retry — " + ", ".join(missing))
    return env


def main():
    global HOST, LOCAL, OPTIONS
    cli = argparse.ArgumentParser(description="Inspect a plan or explicitly execute all steps with --check.")
    cli.add_argument("--check", action="store_true", help="Send the reviewed requests once and exit")
    cli.add_argument("--json", action="store_true", help="Stable summary for --check without HTTP traces")
    cli.add_argument("--junit", metavar="FILE", help="Also write --check results as JUnit XML")
    cli.add_argument("--timeout", type=float, default=15, help="Socket timeout in seconds (default 15)")
    cli.add_argument("--retries", type=int, choices=range(4), default=0, help="Extra attempts for GET, HEAD and OPTIONS")
    OPTIONS = cli.parse_args()
    # A step name the terminal cannot show must not stop the run.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    if not 0 < OPTIONS.timeout <= 120:
        cli.error("Set --timeout above 0 and at most 120 seconds")
    if OPTIONS.json and not OPTIONS.check:
        cli.error("Use --json with --check")
    if OPTIONS.junit and not OPTIONS.check:
        cli.error("Use --junit with --check")
    if OPTIONS.junit and not Path(OPTIONS.junit).resolve().parent.is_dir():
        cli.error("Create the folder for --junit first")
    if not PLAN:
        cli.error("Build a kit first with scripts/build.py")
    with ThreadingHTTPServer(("127.0.0.1", 0), Inspector) as server:
        HOST = f"127.0.0.1:{server.server_port}"
        LOCAL = "http://" + HOST
        if OPTIONS.check:
            try:
                env = environment()
            except (ValueError, OSError) as exc:
                cli.error(str(exc))
            origin = LOCAL if PLAN["origin"] == "demo" else PLAN["origin"]
            if origin == LOCAL:
                threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                results = run(origin, env, OPTIONS.timeout, OPTIONS.retries)
            finally:
                if origin == LOCAL:
                    server.shutdown()
            report = [dict(step=i, state=r["state"], detail=r["detail"], attempts=r["attempts"])
                      for i, r in enumerate(results, 1)]
            if OPTIONS.junit:
                junit(results, OPTIONS.junit)
            if OPTIONS.json:
                print(json.dumps(report))
            else:
                for step, row in zip(PLAN["steps"], report):
                    print(f'{row["state"]:7}  {step["name"]}  {row["detail"]}')
            return int(any(r["state"] != "Passed" for r in report))
        print(LOCAL, flush=True)
        webbrowser.open(LOCAL)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
