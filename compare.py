#!/usr/bin/env python3
"""Draw several runs side by side, in the style of heatmap-reference.html, and optionally record the video.

  python3 compare.py spec.json -o out.html [--video out.mp4]
spec.json: {"title", "note", "sub", "end_title", "foot", "panels": [{"name", "end_line", "run": run.json, "cost": 6.75}]}
"scratch" is an optional pattern for throwaway files inside the project.
end_title and end_line appear when every run has finished.
Open out.html to see it fill in, or out.html#final for the finished picture.
The video needs google-chrome and ffmpeg. Frames are drawn one by one, so it never stutters.
"""
import argparse
import collections
import http.server
import json
import re
import subprocess
import tempfile

ROWS = 36
GROUPS = [("Not files", r"^\("), ("Database", r"/prisma/|\.sql$"), ("API", r"^apps/api/(src|scripts)/"), ("API tests", r"^apps/api/test/"),
          ("App tests", r"^apps/mobile/.*(\.test\.tsx?$|/test/|jest)"), ("App", r"^apps/mobile/src/"), ("Setup, docs", r".")]
NOT_FILES = {"(tests and checks)": "Tests and checks", "(other commands)": "Other commands", "(scratch files)": "Scratch files",
             "(skill instructions)": "Skill instructions"}
SKIP = re.compile(r"\.(png|jpe?g|gif|svg|ico|log|tmp)$|(^|/)(node_modules|\.git|\.expo)(/|$)", re.I)

HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Heat map</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Libre+Franklin:wght@500;700;800&amp;display=swap">
<style>body{margin:0;background:#fff}canvas{display:block;width:1080px;height:1350px}</style></head><body>
<canvas id="c" width="1080" height="1350" role="img" aria-label="Heat maps of files over time, one per setup"></canvas><script>
const D=__DATA__,{panels:P,rows,groups,end:END,bin:BIN,cap}=D,NB=Math.ceil(END/BIN),n=P.length,L=244,GAP=14,PW=(1032-L-GAP*(n-1))/n,T=322,B=1190,FG=9;
const RAMP=['#fbf1ef','#fbd9d1','#f7b3a5','#ee8573','#dc5347','#bb2436','#8b0d2f','#560523'],INK='#1c1420',SOFT='#5d5362',F=(w,s)=>`${w} ${s}px "Libre Franklin", Arial`;
const BIG=24,few=groups[0][0]==='Not files'?groups[0][1]:0,RH=(B-T-FG*(groups.length-1)-few*BIG)/(rows.length-few),Hr=rows.map((_,i)=>i<few?BIG:RH),Y=[],BAND=[];{let y=T,i=0;for(const[g,c]of groups){const y0=y;for(let k=0;k<c;k++){Y[i]=y;y+=Hr[i++]}BAND.push([g,y0,y-y0]);y+=FG}}
const tot=rows.map(()=>0);for(const p of P){p.h=rows.map(()=>new Float32Array(NB));for(const[s,d,f]of p.events){tot[f]+=d;for(let t=s;t<s+d-1e-6;){const b=Math.floor(t/BIN+1e-9),e=Math.min(s+d,(b+1)*BIN);if(b<NB)p.h[f][b]+=e-t;t=e}}}
const col=v=>v<=.01?RAMP[0]:RAMP[Math.min(7,1+Math.floor(Math.sqrt(v/cap)*7))],cv=document.getElementById('c'),g=cv.getContext('2d');
const clock=s=>Math.floor(s/60)+':'+String(Math.floor(s%60)).padStart(2,'0');
function wrap(t,x,y,w,lh){let l='';for(const k of t.split(' ')){if(l&&g.measureText(l+' '+k).width>w){g.fillText(l,x,y);y+=lh;l=k}else l=l?l+' '+k:k}g.fillText(l,x,y)}
function draw(t){g.setTransform(cv.width/1080,0,0,cv.width/1080,0,0);g.fillStyle='#fff';g.fillRect(0,0,1080,1350);g.textBaseline='alphabetic';g.fillStyle=INK;
 g.textAlign='left';g.font=F(800,62);g.letterSpacing='-1.2px';wrap(t<END?D.title:D.end_title,48,92,D.note?740:984,62);g.letterSpacing='0px';g.font=F(500,23);g.fillText(D.sub,48,204);g.font=F(700,22);g.textAlign='right';wrap(D.note,1032,64,220,29);
 const cw=PW*BIN/END;P.forEach((p,i)=>{const X=L+i*(PW+GAP),now=Math.min(t,p.end);
  rows.forEach((_,f)=>{g.fillStyle=RAMP[0];g.fillRect(X,Y[f],PW,Hr[f]-1.2);for(let b=0;b<NB&&b*BIN<now;b++){const v=p.h[f][b];if(v>.01){g.fillStyle=col(v);g.fillRect(X+b*cw,Y[f],Math.min(cw+.4,PW-b*cw),Hr[f]-1.2)}}});
  g.fillStyle=INK;for(const[s,,f,o]of p.events)if(o==='edit'&&s<now)g.fillRect(X+s/END*PW-1,Y[f]-.6,2.2,Hr[f]);
  if(t<p.end)g.fillRect(X+t/END*PW-1,T-6,2,B-T+12);else{const x=X+p.end/END*PW;g.beginPath();g.moveTo(x,B+4);g.lineTo(x-7,B+17);g.lineTo(x+7,B+17);g.closePath();g.fill()}
  g.textAlign='left';g.font=F(800,25);g.fillText(p.name,X,254);g.font=F(500,22);g.fillText(t<p.end?clock(now):`${Math.round(p.end/60)} min, $${p.cost.toFixed(2)}`,X,281);if(t>=END){g.font=F(800,25);g.fillText(p.end_line,X,310)}
  g.font=F(500,19);g.fillStyle=SOFT;for(let m=0;m*60<=END;m+=5){g.textAlign=m?'center':'left';g.fillText(m,X+m*60/END*PW,B+40)}});
 g.textAlign='left';g.fillText('Minutes',48,B+40);
 for(const[a,y]of BAND){g.font=F(800,22);g.fillStyle=INK;if(y>T||!few)g.fillText(a,48,y+18);if(y>T)g.fillRect(48,y-FG/2-.75,984,1.5)}
 g.textAlign='left';g.font=F(700,19);for(let f=0;f<few;f++)g.fillText(rows[f],48,Y[f]+18);g.font=F(500,19);const used=BAND.map(b=>b[1]+18);g.textAlign='right';
 for(const f of rows.map((_,i)=>i).sort((a,b)=>tot[b]-tot[a])){if(f<few)continue;const b=BAND.findLast(b=>Y[f]>=b[1]-1);let y=Math.max(Y[f]+RH/2+6,b[1]+39);while(used.some(u=>Math.abs(u-y)<21))y+=2;if(y>b[1]+b[2]+3||y-Y[f]>70)continue;used.push(y);
  let s=rows[f];while(g.measureText(s).width>168)s=s.slice(0,-2).replace(/…?$/,'…');g.fillStyle=SOFT;g.fillText(s,L-24,y);g.strokeStyle='#a79dab';g.lineWidth=1.2;g.beginPath();g.moveTo(L-20,y-6);g.lineTo(L-3,Y[f]+RH/2);g.stroke()}
 g.textAlign='left';g.fillStyle=INK;g.font=F(500,20);wrap(D.foot,48,1270,610,27);
 RAMP.forEach((c,i)=>{g.fillStyle=c;g.fillRect(728+i*38,1256,36,20)});g.fillStyle=INK;g.fillText('No time',728,1302);g.textAlign='right';g.fillText(`${cap} s or more`,1030,1302)}
const FILL=20,HOLD=5,FPS=30;const fonts=Promise.all([F(800,25),F(700,20),F(500,20)].map(f=>document.fonts.load(f))).catch(()=>{});
fonts.then(async()=>{if(location.hash==='#record'){for(let i=0;i<(FILL+HOLD)*FPS;i++){draw(Math.min(END,i/FPS/FILL*END));const b=await new Promise(r=>cv.toBlob(r,'image/jpeg',.95));await fetch('/frame',{method:'POST',body:b})}await fetch('/done',{method:'POST'});return}
 if(location.hash==='#final'||matchMedia('(prefers-reduced-motion: reduce)').matches)return draw(END);
 const t0=performance.now(),loop=q=>{draw(Math.min(END,Math.max(0,q-t0)/1000%(FILL+HOLD)/FILL*END));requestAnimationFrame(loop)};requestAnimationFrame(loop)});
</script></body></html>"""


def short(f):
    if f in NOT_FILES:
        return NOT_FILES[f]
    return "migration" if f.endswith("migration.sql") else re.sub(r"\.(tsx?|mjs|cjs|json|prisma|md)$", "", f.split("/")[-1])


def build(spec):
    runs = [json.load(open(p["run"])) for p in spec["panels"]]
    total = collections.Counter()
    for r in runs:
        for e in r["events"]:
            if re.search(spec.get("scratch") or "(?!)", e["file"]):  # throwaway scripts kept inside a copy of the project
                e["file"] = "(scratch files)"
            if not SKIP.search(e["file"]):
                total[e["file"]] += e["dur"]
    keep = [f for f in total if f.startswith("(")] + [f for f, _ in total.most_common() if not f.startswith("(")][:ROWS]
    where = {f: next(i for i, (_, rx) in enumerate(GROUPS) if re.search(rx, f)) for f in keep}
    order = sorted(keep, key=lambda f: (where[f], -total[f]))
    idx, counts = {f: i for i, f in enumerate(order)}, collections.Counter(where.values())
    end = max(r["summary"]["active_seconds"] for r in runs) * 1.01
    bin_s = next(b for b in (15, 30, 60, 120, 300) if end / b <= 60)
    print(f"{len(order)} rows hold {sum(total[f] for f in keep) / sum(total.values()):.0%} of the time; {len(total) - len(order)} files with little time are left out")
    return dict(title=spec["title"], end_title=spec["end_title"], foot=spec["foot"], note=spec["note"], sub=spec["sub"].format(files=len([f for f in order if f[0] != "("]), bin=bin_s),
                end=end, bin=bin_s, cap=round(bin_s * .6), rows=[short(f) for f in order], groups=[[GROUPS[i][0], counts[i]] for i in sorted(counts)],
                panels=[dict(name=p["name"], end_line=p["end_line"], cost=p["cost"], end=r["summary"]["active_seconds"],
                             events=[[e["start"], e["dur"], idx[e["file"]], e["op"]] for e in r["events"] if e["file"] in idx])
                        for p, r in zip(spec["panels"], runs)])


def record(html, out):
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", "30", "-c:v", "mjpeg", "-i", "-",
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out],
                          stdin=subprocess.PIPE)
    state = {"done": False}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.answer(html.encode() if self.path == "/" else b"")

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.path == "/frame":
                ff.stdin.write(body)
            self.answer(b"")
            state["done"] |= self.path == "/done"

        def answer(self, body):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    srv.timeout = 1
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as prof:
        ch = subprocess.Popen(["google-chrome", "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={prof}/p",
                               f"http://127.0.0.1:{srv.server_port}/#record"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        while not state["done"] and ch.poll() is None:
            srv.handle_request()
        ch.terminate()
        ch.wait()
    ff.stdin.close()
    ff.wait()
    if not state["done"]:
        raise SystemExit("Chrome stopped before the video was finished")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--video")
    a = ap.parse_args()
    page = HTML.replace("__DATA__", json.dumps(build(json.load(open(a.spec))), ensure_ascii=False).replace("</", "<\\/"))
    with open(a.out, "w") as f:
        f.write(page)
    if a.video:
        record(page, a.video)
