#!/usr/bin/env python3
"""ReCap demo dashboard (standard library only, local machine only).

From the project root:   python3 dashboard/app.py
Then open:               http://127.0.0.1:8000
"""
import csv
import json
import os
import re
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALL = os.path.join(ROOT, "results", "t3_burst.csv")
SAVED = os.path.join(ROOT, "results", "demo_saved.csv")   # frozen copy
ADDRESS = ("127.0.0.1", 8000)

# key: (label, CSV policy, coalesce ms, order). Only these can be run.
METHODS = {
    "base": ("Baseline", "baseline_a", "0", "fifo"),
    "group": ("Grouping", "coalesce_50ms", "50", "fifo"),
    "prio": ("Grouping + priority", "priority_50ms", "50", "priority"),
}
live = {"running": False, "method": None, "result": None, "error": None}
lock = threading.Lock()


def read_rows(path):
    if not os.path.exists(path):
        return []
    with open(path) as handle:
        return list(csv.DictReader(handle))


def summary():
    out = []
    rows = read_rows(SAVED)
    for key, (label, policy, _, _) in METHODS.items():
        item = {"key": key, "label": label}
        for cls in ("p1", "p3"):
            v = [float(r[cls + "_outage_ms"]) for r in rows
                 if r["policy"] == policy and r.get(cls + "_outage_ms")]
            item[cls] = ({"mean": sum(v) / len(v), "min": min(v),
                          "max": max(v), "runs": len(v)} if v else None)
        out.append(item)
    return out


def run_test(key):
    _, policy, coalesce, order = METHODS[key]
    env = dict(os.environ, RECAP_COALESCE_MS=coalesce, RECAP_ORDER=order)
    before = len(read_rows(ALL))
    result = error = None
    try:
        done = subprocess.run(["scripts/run_t3.sh", "5", "200", "1"], cwd=ROOT,
                              env=env, capture_output=True, text=True,
                              timeout=240)
        rows = read_rows(ALL)
        if len(rows) > before and rows[-1]["policy"] == policy:
            result = {"p1": float(rows[-1]["p1_outage_ms"]),
                      "p3": float(rows[-1]["p3_outage_ms"])}
        else:
            error = (done.stdout + done.stderr)[-600:]
    except Exception as exc:
        error = str(exc)
    live.update(running=False, result=result, error=error)


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReCap recovery dashboard</title>
<style>
:root{--bg:#f5f7fa;--card:#fff;--ink:#14213d;--p1:#c0392b;--p3:#7f8c8d;color-scheme:light}
@media(prefers-color-scheme:dark){:root{--bg:#0b132b;--card:#1c2541;--ink:#eef2f8;--p1:#ff6b6b;--p3:#9aa5b1;color-scheme:dark}}
body{margin:0;background:var(--bg);color:var(--ink);font:16px system-ui,sans-serif}
main{max-width:900px;margin:auto;padding:24px}
section{background:var(--card);border-radius:10px;padding:16px;margin:14px 0}
.row{display:grid;grid-template-columns:40px 1fr 190px;gap:10px;align-items:center;margin:6px 0}
.bar{height:18px;border-radius:4px}
button{font:inherit;padding:10px 16px;margin:0 8px 8px 0;cursor:pointer}
pre{white-space:pre-wrap}
</style>
<main><h1>ReCap: recover what matters first</h1>
<p>5 links fail, 600 flow groups. Outage in milliseconds, lower is better. Mininet test.</p>
<div id="saved"></div>
<section><h2>Live failure test</h2><div id="buttons"></div>
<p id="status">Choose a method. One run takes about a minute.</p><pre id="log"></pre></section></main>
<script>
const $=id=>document.getElementById(id);
function el(tag,text,parent){const e=document.createElement(tag);e.textContent=text;parent.appendChild(e);return e}
async function load(){
 const data=await (await fetch('/api/summary')).json();
 const top=Math.max(1,...data.flatMap(m=>[m.p1,m.p3]).filter(Boolean).map(s=>s.mean));
 $('saved').textContent='';
 for(const m of data){
  const card=el('section','',$('saved'));el('h2',m.label,card);
  for(const c of ['p1','p3']){
   const s=m[c],row=el('div','',card);row.className='row';el('b',c.toUpperCase(),row);
   const bar=el('div','',el('div','',row));bar.className='bar';
   bar.style.background='var(--'+c+')';bar.style.width=(s?s.mean/top*100:0)+'%';
   el('span',s?`${s.mean.toFixed(0)} ms (${s.min.toFixed(0)}-${s.max.toFixed(0)}, ${s.runs} runs)`:'no data',row);
  }
  const b=el('button','Run '+m.label,$('buttons').querySelector('[data-k="'+m.key+'"]')?document.createElement('div'):$('buttons'));
  b.dataset.k=m.key;b.onclick=()=>start(m.key);
 }
}
async function start(key){
 const r=await fetch('/api/run/'+key,{method:'POST',headers:{'X-ReCap':'1'}});
 if(!r.ok){$('status').textContent=(await r.json()).error;return}
 poll();
}
async function poll(){
 const s=await (await fetch('/api/status')).json();
 document.querySelectorAll('button').forEach(b=>b.disabled=s.running);
 $('log').textContent=s.error||'';
 if(s.running){$('status').textContent='Running '+s.method+': breaking 5 links...';setTimeout(poll,2000)}
 else if(s.result)$('status').textContent=`Live ${s.method}: P1 ${s.result.p1.toFixed(0)} ms, P3 ${s.result.p3.toFixed(0)} ms (single run)`;
 else if(s.error)$('status').textContent='Live run failed. Saved results above are still valid.';
}
load().then(poll);
</script></html>"""


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json"):
        data = (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        return self.headers.get("Host") in ("127.0.0.1:8000", "localhost:8000")

    def do_GET(self):
        if not self.local():
            return self.reply(403, {"error": "local only"})
        if self.path == "/":
            return self.reply(200, PAGE, "text/html")
        if self.path == "/api/summary":
            return self.reply(200, summary())
        if self.path == "/api/status":
            return self.reply(200, live)
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        # The custom header stops other websites from starting a test.
        if not self.local() or self.headers.get("X-ReCap") != "1":
            return self.reply(403, {"error": "not allowed"})
        key = self.path.rsplit("/", 1)[-1]
        if key not in METHODS:
            return self.reply(404, {"error": "unknown method"})
        if subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode:
            return self.reply(409, {"error": "sudo expired: restart the dashboard"})
        with lock:
            if live["running"]:
                return self.reply(409, {"error": "a test is already running"})
            live.update(running=True, method=METHODS[key][0], result=None,
                        error=None)
        threading.Thread(target=run_test, args=(key,), daemon=True).start()
        self.reply(202, {"ok": True})

    def log_message(self, *args):
        pass


def keep_sudo_alive():
    while True:
        time.sleep(60)
        subprocess.run(["sudo", "-n", "-v"], capture_output=True)


if __name__ == "__main__":
    if not os.path.exists(SAVED) and os.path.exists(ALL):
        shutil.copy(ALL, SAVED)
    print("Enter your password so the live test can run Mininet.")
    subprocess.run(["sudo", "-v"], check=True)
    threading.Thread(target=keep_sudo_alive, daemon=True).start()
    print("Dashboard: http://127.0.0.1:8000   (Ctrl+C to stop)")
    ThreadingHTTPServer(ADDRESS, Handler).serve_forever()
