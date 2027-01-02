#!/usr/bin/env python3
"""ReCap demo dashboard (standard library only, local machine only).

From the project root:   python3 dashboard/app.py
Then open:               http://127.0.0.1:8000
"""
import csv
import json
import os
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


def failover():
    rows = read_rows(os.path.join(ROOT, "results", "failover.csv"))
    out = []
    for n in ("1", "2", "5"):
        item = {"failures": n}
        for key, policy in (("off", "priority_50ms"), ("on", "priority_50ms_ff")):
            v = [float(r["p1_outage_ms"]) for r in rows
                 if r["policy"] == policy and r["failures"] == n]
            item[key] = "%.0f ms" % (sum(v) / len(v)) if v else "-"
        out.append(item)
    return out


def run_heal():
    result = error = None
    try:
        done = subprocess.run(["scripts/run_selfheal.sh"], cwd=ROOT,
                              capture_output=True, text=True, timeout=240)
        found = [x for x in done.stdout.splitlines() if x.startswith("SELFHEAL")]
        if found:
            result = {"heal": found[-1]}
        else:
            error = (done.stdout + done.stderr)[-600:]
    except Exception as exc:
        error = str(exc)
    live.update(running=False, result=result, error=error)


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
<title>ReCap recovery console</title>
<style>
:root{--bg:#f3f6f7;--panel:#fff;--ink:#102a33;--mute:#4e6872;--line:#d3dee2;--p1:#c2410c;--p3:#55638c;--ok:#0f6f66;--bad:#b42318;color-scheme:light}
@media(prefers-color-scheme:dark){:root{--bg:#0a151a;--panel:#112229;--ink:#e4eff2;--mute:#93abb4;--line:#284049;--p1:#ff9257;--p3:#aab7e0;--ok:#4fd1bf;--bad:#ff7b72;color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 Ubuntu,system-ui,sans-serif}
main{max-width:1240px;margin:auto;padding:32px 24px;display:grid;grid-template-columns:minmax(0,7fr) minmax(0,5fr);gap:24px;align-items:start}
header,.wide{grid-column:1/-1}h1{margin:0 0 6px;font-size:clamp(28px,4vw,44px);line-height:1.1;letter-spacing:-.025em;font-weight:500}
h2{margin:0 0 12px;font-size:19px;font-weight:500}p{margin:6px 0;color:var(--mute);max-width:70ch}
section{background:var(--panel);border-radius:6px;padding:20px}
svg{width:100%;height:auto}.link{stroke:var(--line);stroke-width:4;transition:stroke .4s,opacity .4s}
.link.fixed{stroke:var(--ok)}.link.down{stroke:var(--bad);stroke-dasharray:5 9}
.node{fill:var(--panel);stroke:var(--ink);stroke-width:2}.host{stroke:var(--mute)}
text{fill:var(--ink);font-size:14px;text-anchor:middle}.sub{fill:var(--mute);font-size:12px}
#caption{font-size:18px;color:var(--ink);min-height:3em}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}
button{font:inherit;color:var(--ink);background:transparent;border:1px solid var(--line);border-radius:4px;padding:8px 14px;cursor:pointer}
button:hover{border-color:var(--ok)}button:focus-visible{outline:3px solid var(--ok);outline-offset:2px}
button[aria-pressed=true],button.primary{background:var(--ok);border-color:var(--ok);color:var(--panel)}
button:disabled{opacity:.45;cursor:wait}
.meter{display:grid;grid-template-columns:30px 1fr 76px;gap:10px;align-items:center;margin:14px 0;font-variant-numeric:tabular-nums}
.track{height:22px;background:var(--bg)}.fill{height:100%;width:0}.meter span{font-size:20px;text-align:right}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{padding:9px 6px;border-bottom:1px solid var(--line);text-align:right}th{font-weight:500;color:var(--mute)}td:first-child,th:first-child{text-align:left}
tr.sel{background:var(--bg);font-weight:700}.side{display:grid;gap:24px}
@media(max-width:860px){main{grid-template-columns:minmax(0,1fr);padding:16px}}
@media(prefers-reduced-motion:reduce){.link{transition:none}}
.stage{background:radial-gradient(circle at 50% 45%,#123a4a,#061017 70%);color:#e4eff2;--panel:#0d2430;--ink:#e4eff2;--mute:#8fb3c0;--line:#2d6474;--ok:#3ee6c9;--bad:#ff6b6b;--p1:#ff9a4d;--p3:#a9b8ff}
.stage p,.stage #caption{color:var(--ink)}.stage .link{filter:drop-shadow(0 0 3px #2d6474)}.stage .link.down{filter:none}
.stage circle[r="6"]{filter:drop-shadow(0 0 6px currentColor)}.hit{stroke:transparent;stroke-width:18;cursor:pointer}
.hit:hover+.glow{opacity:1}.glow{stroke:#3ee6c9;stroke-width:7;opacity:0;pointer-events:none}
.steps{grid-column:1/-1;display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:16px;margin:0;padding:0;list-style-position:inside}
.steps li{border-top:3px solid var(--ok);padding-top:8px}
</style>
<main>
<header><h1>When links break, restore critical traffic first</h1><p>ReCap in a Mininet network: 600 flow groups, up to five failed links. Outage is how long packets stop arriving, so lower is better.</p></header>
<ol class="steps"><li>Links break.</li><li>The controller waits 50 ms to collect the failures.</li><li>It restores critical traffic (P1) first.</li><li>Then P2 and P3 follow.</li></ol>
<section class="stage"><h2>Live network: click any link to break it</h2>
<svg id="net" viewBox="0 0 640 400" role="img" aria-label="Six switches and six hosts with primary and backup hubs"></svg>
<p id="caption" aria-live="polite">All links up. Orange dots are P1, blue-grey dots are P3.</p>
<button class="primary" id="play">Show a failure</button>
<p>Clicking shows the route on the diagram only. It does not run Mininet. The failure replay is slowed 10 times.</p></section>
<div class="side">
<section><h2>Recovery method</h2><div class="tabs" id="tabs"></div>
<div class="meter"><b>P1</b><div class="track"><div class="fill" id="f1" style="background:var(--p1)"></div></div><span id="v1">-</span></div>
<div class="meter"><b>P3</b><div class="track"><div class="fill" id="f3" style="background:var(--p3)"></div></div><span id="v3">-</span></div></section>
<section><h2>Saved results, mean outage</h2><table><thead><tr><th>Method</th><th>P1</th><th>P3</th><th>Runs</th></tr></thead><tbody id="rows"></tbody></table></section>
<section><h2>Live failure test</h2><div class="tabs" id="live"><button id="heal">Run self-healing test</button></div><p id="status" aria-live="polite">One real run takes about a minute.</p><pre id="log" style="white-space:pre-wrap"></pre></section>
</div>
<section class="wide"><h2>Fast failover: P1 outage, off and on</h2><table><thead><tr><th>Failed links</th><th>Failover off</th><th>Failover on</th></tr></thead><tbody id="ff"></tbody></table>
<p>Failover helped with one or two failed links. With five it was slower in these runs.</p></section>
</main>
<script>
const $=id=>document.getElementById(id),NS='http://www.w3.org/2000/svg';
const N={h1:[50,70],h2:[50,170],h3:[50,320],h4:[590,70],h5:[590,170],h6:[590,320],s1:[160,110],s2:[160,300],s3:[480,110],s4:[480,300],s5:[320,150],s6:[320,300]};
const L='h1-s1 h2-s1 h3-s2 h4-s3 h5-s3 h6-s4 s1-s2 s3-s4 s1-s5 s2-s5 s3-s5 s4-s5 s1-s6 s2-s6 s3-s6 s4-s6 s5-s6'.split(' ');
const DOWN=['s1-s5','s3-s5','s2-s5','s4-s5','s1-s2'];
const PATHS={p1:[['h1','s1','s5','s3','h4'],['h1','s1','s6','s3','h4']],p3:[['h3','s2','s5','s4','h6'],['h3','s2','s6','s4','h6']]};
function svg(tag,a,parent){const e=document.createElementNS(NS,tag);for(const k in a)e.setAttribute(k,a[k]);parent.appendChild(e);return e}
const net=$('net'),lines={};
for(const l of L){const[a,b]=l.split('-');lines[l]=svg('line',{x1:N[a][0],y1:N[a][1],x2:N[b][0],y2:N[b][1],class:'link'},net)}
let manual=null;
const cost=(a,b)=>a=='s6'||b=='s6'?3:1;
function route(a,b){const d={[a]:0},prev={},todo=new Set(Object.keys(N));
 while(todo.size){let u=null;for(const k of todo)if(k in d&&(u===null||d[k]<d[u]))u=k;
  if(u===null)break;todo.delete(u);if(u==b)break;
  for(const l of L){if(manual.has(l))continue;const e=l.split('-');if(!e.includes(u))continue;
   const v=e[0]==u?e[1]:e[0];if(v[0]=='h'&&v!=b)continue;
   const c=d[u]+cost(u,v);if(!(v in d)||c<d[v]){d[v]=c;prev[v]=u}}}
 if(!(b in d))return null;const p=[b];while(p[0]!=a)p.unshift(prev[p[0]]);return p}
let paths={};
function toggle(l){if(!manual){manual=new Set();failedAt=null;for(const k in lines)lines[k].classList.remove('down','fixed')}
 manual.has(l)?manual.delete(l):manual.add(l);lines[l].classList.toggle('down',manual.has(l));
 paths={p1:route('h1','h4'),p3:route('h3','h6')};
 $('caption').textContent=['p1','p3'].map(c=>c.toUpperCase()+': '+(paths[c]?paths[c].join(' \u2192 '):'no route left')).join('. ')}
for(const l of L){const[a,b]=l.split('-'),at={x1:N[a][0],y1:N[a][1],x2:N[b][0],y2:N[b][1]};
 const h=svg('line',{...at,class:'hit'},net);h.onclick=()=>toggle(l);svg('title',{},h).textContent='Break or repair '+l;
 svg('line',{...at,class:'glow'},net)}
for(const k in N){const[x,y]=N[k],host=k[0]=='h';
 svg(host?'circle':'rect',host?{cx:x,cy:y,r:18,class:'node host'}:{x:x-24,y:y-18,width:48,height:36,rx:8,class:'node'},net);
 svg('text',{x,y:y+5},net).textContent=k}
for(const[x,y,t]of[[320,122,'primary hub'],[320,340,'backup hub'],[80,28,'Private cloud'],[560,28,'Public cloud']])svg('text',{x,y,class:'sub'},net).textContent=t;
const dots=['p1','p3'].flatMap(c=>[0,1,2].map(i=>({c,i,e:svg('circle',{r:6,fill:'var(--'+c+')',color:'var(--'+c+')'},net)})));
let data=[],sel='prio',failedAt=null,restore={p1:0,p3:0},liveValues=null;
function point(path,t){const n=path.length-1,s=Math.min(n-1,Math.floor(t*n)),f=t*n-s,a=N[path[s]],b=N[path[s+1]];return[a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f]}
const still=matchMedia('(prefers-reduced-motion: reduce)').matches;
function frame(now){
 const since=failedAt===null?null:now-failedAt;
 const healed=since!==null&&since>=Math.max(restore.p1,restore.p3)+2500;
 if(healed)DOWN.forEach(l=>{lines[l].classList.remove('down');lines[l].classList.add('fixed')});
 for(const d of dots){
  const back=since!==null&&since>=restore[d.c],lost=since!==null&&!back;
  if(manual&&!paths[d.c]){d.e.style.opacity=0;continue}
  const[x,y]=point(manual?paths[d.c]:PATHS[d.c][back&&!healed?1:0],((still?0:now/2600)+d.i/3)%1);
  d.e.setAttribute('cx',x);d.e.setAttribute('cy',y+(d.c=='p1'?-4:4));d.e.style.opacity=lost?0:1}
 if(since!==null){
  for(const c of ['p1','p3']){const n=c[1],t=Math.min(since,restore[c]);$('f'+n).style.width=t/peak()*100+'%';$('v'+n).textContent=Math.round(t/10)+' ms'}
  const a=since>=restore.p1,b=since>=restore.p3;
  $('caption').textContent=a&&b?'Recovered through the backup hub. The five links stay broken.':a?'P1 is back. P3 is still waiting.':b?'P3 is back. P1 is still waiting.':'Five links down. Traffic is interrupted.'}
 if(healed)$('caption').textContent='Links repaired. Traffic has moved back to the primary hub.';
 requestAnimationFrame(frame)}
const peak=()=>10*Math.max(1,...data.flatMap(m=>[m.p1,m.p3]).filter(Boolean).map(s=>s.mean));
function replay(values){
 manual=null;for(const k in lines)lines[k].classList.remove('down','fixed');
 const m=data.find(m=>m.key==sel),v=values||(m&&m.p1&&m.p3&&{p1:m.p1.mean,p3:m.p3.mean});
 if(!v){$('caption').textContent='No saved data for this method.';return}
 restore={p1:v.p1*10,p3:v.p3*10};DOWN.forEach(l=>{lines[l].classList.remove('fixed');lines[l].classList.add('down')});failedAt=performance.now()}
function choose(key,idle){sel=key;document.querySelectorAll('#tabs button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.k==key));
 [...$('rows').children].forEach(r=>r.className=r.dataset.k==key?'sel':'');idle?show():replay()}
function show(){const m=data.find(m=>m.key==sel);for(const c of ['p1','p3']){const n=c[1],v=m&&m[c];
 $('f'+n).style.width=v?v.mean*10/peak()*100+'%':0;$('v'+n).textContent=v?Math.round(v.mean)+' ms':'-'}}
function button(label,parent,fn){const b=document.createElement('button');b.textContent=label;b.onclick=fn;parent.appendChild(b);return b}
async function load(){
 for(const x of await(await fetch('/api/failover')).json()){const r=$('ff').insertRow();
  for(const t of[x.failures,x.off,x.on])r.insertCell().textContent=t}
 data=await(await fetch('/api/summary')).json();
 for(const m of data){
  button(m.label,$('tabs'),()=>choose(m.key)).dataset.k=m.key;
  button('Run '+m.label,$('live'),()=>start(m.key));
  const r=$('rows').insertRow();r.dataset.k=m.key;
  for(const t of[m.label,m.p1?m.p1.mean.toFixed(0)+' ms':'-',m.p3?m.p3.mean.toFixed(0)+' ms':'-',m.p1?m.p1.runs:0])r.insertCell().textContent=t}
 $('play').onclick=()=>replay();$('heal').onclick=async()=>{lock(true);
  const r=await fetch('/api/run/heal',{method:'POST',headers:{'X-ReCap':'1'}});
  if(!r.ok){$('status').textContent=(await r.json()).error;lock(false);return}poll()};requestAnimationFrame(frame);choose(sel,true);poll()}
const lock=on=>document.querySelectorAll('#live button').forEach(b=>b.disabled=on);
async function start(key){
 lock(true);
 try{const r=await fetch('/api/run/'+key,{method:'POST',headers:{'X-ReCap':'1'}});
  if(!r.ok){$('status').textContent=(await r.json()).error;lock(false);return}
  liveValues=key;choose(key);poll()}
 catch(e){$('status').textContent='Dashboard server is not responding.';lock(false)}}
async function poll(){
 const s=await(await fetch('/api/status')).json();lock(s.running);$('log').textContent=s.error||'';
 if(s.running){$('status').textContent='Running '+s.method+' in Mininet...';setTimeout(poll,2000)}
 else if(s.result&&s.result.heal){$('status').textContent=s.result.heal;choose('prio')}
 else if(s.result){$('status').textContent=`Live ${s.method}: P1 ${s.result.p1.toFixed(0)} ms, P3 ${s.result.p3.toFixed(0)} ms (single run)`;
  if(liveValues){replay(s.result);liveValues=null}}
 else if(s.error)$('status').textContent='Live run failed. Saved results are still valid.'}
load();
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
        if self.path == "/api/failover":
            return self.reply(200, failover())
        if self.path == "/api/status":
            return self.reply(200, live)
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        # The custom header stops other websites from starting a test.
        if not self.local() or self.headers.get("X-ReCap") != "1":
            return self.reply(403, {"error": "not allowed"})
        key = self.path.rsplit("/", 1)[-1]
        if key not in METHODS and key != "heal":
            return self.reply(404, {"error": "unknown method"})
        if subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode:
            return self.reply(409, {"error": "sudo expired: restart the dashboard"})
        with lock:
            if live["running"]:
                return self.reply(409, {"error": "a test is already running"})
            live.update(running=True, result=None,
                        method=METHODS[key][0] if key in METHODS else "self-healing",
                        error=None)
        threading.Thread(target=run_heal if key == "heal" else run_test,
                         args=() if key == "heal" else (key,),
                         daemon=True).start()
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
