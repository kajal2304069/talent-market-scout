"""Look and feel for the Streamlit app: theme CSS, 3D animated hero, and the styled brief.

Everything dynamic is HTML-escaped (the brief contains model-written text and scraped job data).
"""
from __future__ import annotations

from html import escape as e

# ============================================================================== page CSS
CSS = """
<style>
:root{--bg:#0a0e1f;--s1:#131a35;--s2:#1b2447;--vio:#8b5cf6;--cyan:#22d3ee;--pink:#f472b6;--txt:#e8ecff;--mut:#98a2c8;
--ok:#34d399;--warn:#fbbf24;--bad:#fb7185;--line:rgba(139,92,246,.28)}
.stApp{background:radial-gradient(1100px 620px at 8% -8%,rgba(139,92,246,.28),transparent 60%),
radial-gradient(900px 520px at 100% 0%,rgba(34,211,238,.16),transparent 55%),
radial-gradient(800px 500px at 50% 110%,rgba(244,114,182,.14),transparent 60%),var(--bg)}
header[data-testid="stHeader"]{background:transparent}
.block-container{max-width:1180px;padding:1rem clamp(.8rem,3vw,2rem) 4rem;position:relative;z-index:1}
h1,h2,h3{letter-spacing:-.01em}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#10163a,#0a0e24);border-right:1px solid var(--line)}
[data-testid="stForm"]{background:rgba(19,26,53,.72);backdrop-filter:blur(10px);border:1px solid var(--line);border-radius:20px;
padding:clamp(.8rem,2.5vw,1.4rem);box-shadow:0 24px 50px -24px rgba(0,0,0,.7)}
[data-baseweb="input"]>div,[data-baseweb="select"]>div{background:#0e1531!important;border-radius:12px!important;border:1px solid var(--line)!important}
[data-baseweb="input"]>div:focus-within,[data-baseweb="select"]>div:focus-within{border-color:var(--cyan)!important;box-shadow:0 0 0 3px rgba(34,211,238,.18)}
input{font-size:16px!important}
.stButton>button,[data-testid="stFormSubmitButton"]>button,.stDownloadButton>button{min-height:46px;border-radius:12px;font-weight:700;
border:1px solid var(--line);transition:transform .18s ease,box-shadow .18s ease}
.stButton>button:hover,[data-testid="stFormSubmitButton"]>button:hover,.stDownloadButton>button:hover{transform:translateY(-2px);
box-shadow:0 12px 24px -10px rgba(139,92,246,.6)}
button[kind="primary"],button[kind="primaryFormSubmit"]{background:linear-gradient(90deg,#7c3aed,#8b5cf6 45%,#22d3ee)!important;border:0!important;color:#fff!important}
[data-testid="stAlert"]{border-radius:14px;border:1px solid var(--line)}
[data-testid="stExpander"]{border:1px solid var(--line);border-radius:16px;background:rgba(19,26,53,.55)}
/* ---- 3D floating cubes behind the page (pure CSS) ---- */
.bg3d{position:fixed;inset:0;pointer-events:none;z-index:0;overflow:hidden;perspective:1100px}
.cw{position:absolute;animation:flt 11s ease-in-out infinite}
.cube{--h:calc(var(--s)/2);width:var(--s);height:var(--s);position:relative;transform-style:preserve-3d;animation:spin var(--d) linear infinite}
.cube i{position:absolute;inset:0;border:1px solid rgba(139,92,246,.45);background:rgba(139,92,246,.06);box-shadow:inset 0 0 14px rgba(34,211,238,.12)}
.cube i:nth-child(1){transform:translateZ(var(--h))}.cube i:nth-child(2){transform:rotateY(180deg) translateZ(var(--h))}
.cube i:nth-child(3){transform:rotateY(90deg) translateZ(var(--h))}.cube i:nth-child(4){transform:rotateY(-90deg) translateZ(var(--h))}
.cube i:nth-child(5){transform:rotateX(90deg) translateZ(var(--h))}.cube i:nth-child(6){transform:rotateX(-90deg) translateZ(var(--h))}
@keyframes spin{to{transform:rotateX(360deg) rotateY(360deg)}}
@keyframes flt{0%,100%{transform:translateY(0)}50%{transform:translateY(-26px)}}
@keyframes rise{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
/* ---- cards with a 3D tilt on hover ---- */
.grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));margin:14px 0}
.card{background:linear-gradient(160deg,rgba(27,36,71,.92),rgba(14,21,49,.92));border:1px solid var(--line);border-radius:18px;padding:16px 18px;
transition:transform .25s ease,box-shadow .25s ease;animation:rise .5s ease both}
.card:hover{transform:perspective(900px) rotateX(3deg) rotateY(-4deg) translateY(-4px);box-shadow:0 26px 42px -20px rgba(139,92,246,.5)}
.kpi .l{font-size:12px;text-transform:uppercase;letter-spacing:.09em;color:var(--mut)}
.kpi .v{font-size:clamp(22px,4.2vw,31px);font-weight:800;color:#fff;margin:4px 0 2px;overflow-wrap:anywhere}
.kpi .s{font-size:12.5px;color:var(--mut)}
.sec{font-size:clamp(18px,3vw,22px);font-weight:800;margin:26px 0 8px;color:#fff;display:flex;align-items:center;gap:10px}
.sec:before{content:"";width:6px;height:22px;border-radius:4px;background:linear-gradient(var(--vio),var(--cyan))}
.pill{display:inline-block;padding:3px 11px;border-radius:999px;font-size:12px;font-weight:800;white-space:nowrap}
.High,.Favourable{background:rgba(52,211,153,.14);color:var(--ok);border:1px solid rgba(52,211,153,.45)}
.Medium,.Competitive{background:rgba(251,191,36,.13);color:var(--warn);border:1px solid rgba(251,191,36,.45)}
.Low{background:rgba(148,163,184,.14);color:#cbd5e1;border:1px solid rgba(148,163,184,.4)}
.Hard{background:rgba(251,113,133,.14);color:var(--bad);border:1px solid rgba(251,113,133,.45)}
.ins{display:flex;gap:12px;align-items:flex-start;padding:12px 4px;border-bottom:1px solid rgba(255,255,255,.07)}
.ins:last-child{border-bottom:0}.ins .t{flex:1;line-height:1.5}.ins .n{font-size:12px;color:var(--mut);margin-top:4px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}
.chip{padding:6px 12px;border-radius:999px;background:rgba(139,92,246,.16);border:1px solid rgba(139,92,246,.45);font-size:13px;font-weight:600}
.band{position:relative;height:12px;border-radius:99px;margin:26px 6px 8px;background:linear-gradient(90deg,#7c3aed,#22d3ee)}
.band b{position:absolute;top:-6px;width:4px;height:24px;border-radius:3px;background:#fff;box-shadow:0 0 12px #fff;transform:translateX(-50%)}
.bandl{display:flex;justify-content:space-between;font-size:13px;color:var(--mut);gap:8px;flex-wrap:wrap}
.bar{display:grid;grid-template-columns:minmax(90px,170px) 1fr auto;gap:10px;align-items:center;margin:8px 0;font-size:14px}
.bar .tr{height:10px;border-radius:99px;background:rgba(255,255,255,.08);overflow:hidden}
.bar .fl{height:100%;border-radius:99px;background:linear-gradient(90deg,#8b5cf6,#22d3ee);transform-origin:left;animation:grow .9s ease both}
@keyframes grow{from{transform:scaleX(0)}}
.bar span:first-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.bar .c{color:var(--mut);font-size:12.5px}
.two{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr))}
.note{font-size:14px;line-height:1.55}.note li{margin:3px 0}
.warn{border-left:4px solid var(--warn);background:rgba(251,191,36,.08);padding:10px 14px;border-radius:10px;margin:8px 0;font-size:14px}
.steps .card{text-align:left}.steps .num{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;font-weight:800;
background:linear-gradient(135deg,var(--vio),var(--cyan));margin-bottom:8px}.steps b{display:block;margin-bottom:2px}.steps span{color:var(--mut);font-size:13.5px}
.hint{color:var(--mut);font-size:13px}
@media(max-width:900px){.bg3d{opacity:.55}.cw.hide-s{display:none}}
@media(max-width:560px){.bar{grid-template-columns:1fr auto}.bar .tr{grid-column:1/-1;order:3}.card:hover{transform:none}.cw{display:none}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>
"""

BG3D = """
<div class="bg3d" aria-hidden="true">
<div class="cw" style="left:4%;top:18%"><div class="cube" style="--s:70px;--d:26s"><i></i><i></i><i></i><i></i><i></i><i></i></div></div>
<div class="cw hide-s" style="right:6%;top:40%;animation-delay:-3s"><div class="cube" style="--s:110px;--d:34s"><i></i><i></i><i></i><i></i><i></i><i></i></div></div>
<div class="cw" style="left:12%;bottom:8%;animation-delay:-6s"><div class="cube" style="--s:54px;--d:20s"><i></i><i></i><i></i><i></i><i></i><i></i></div></div>
<div class="cw hide-s" style="right:22%;bottom:14%;animation-delay:-8s"><div class="cube" style="--s:80px;--d:30s"><i></i><i></i><i></i><i></i><i></i><i></i></div></div>
<div class="cw hide-s" style="left:46%;top:6%;animation-delay:-2s"><div class="cube" style="--s:40px;--d:18s"><i></i><i></i><i></i><i></i><i></i><i></i></div></div>
</div>
"""

# ============================================================================== 3D hero (three.js inside an iframe)
HERO = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
html,body{margin:0;height:100%;overflow:hidden;background:transparent;font-family:Inter,system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
.wrap{position:relative;height:100%;border-radius:22px;overflow:hidden;border:1px solid rgba(139,92,246,.4);
background:radial-gradient(600px 300px at 80% 20%,rgba(34,211,238,.25),transparent 60%),linear-gradient(135deg,#1a1250 0%,#2b1a73 50%,#0d3556 100%)}
canvas{position:absolute;inset:0;width:100%;height:100%;display:block}
.txt{position:absolute;left:clamp(16px,4vw,46px);top:50%;transform:translateY(-50%);width:min(54%,520px);color:#fff;z-index:2}
.k{letter-spacing:.2em;font-size:clamp(10px,1.5vw,12px);text-transform:uppercase;color:#a5b4fc;font-weight:700}
h1{margin:.28em 0 .25em;font-size:clamp(25px,5.4vw,48px);line-height:1.04;font-weight:800;
background:linear-gradient(90deg,#fff,#c4b5fd 55%,#67e8f9);-webkit-background-clip:text;background-clip:text;color:transparent}
p{margin:0;font-size:clamp(12.5px,1.9vw,16px);color:#d0d8ff;line-height:1.45}
@media(max-width:560px){.txt{width:calc(100% - 32px);top:auto;bottom:16px;transform:none}}
</style></head><body><div class="wrap"><canvas id="c"></canvas>
<div class="txt"><div class="k">AI hiring-market intelligence</div><h1>Talent Market Scout</h1>
<p>Ask for any role and location. Get a brief of open jobs, pay, in-demand skills and hiring outlook, built from real postings.</p></div></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script>
(function(){
if(typeof THREE==='undefined'){return;}
var cv=document.getElementById('c'),R=new THREE.WebGLRenderer({canvas:cv,alpha:true,antialias:true});
R.setPixelRatio(Math.min(window.devicePixelRatio||1,2));
var S=new THREE.Scene(),C=new THREE.PerspectiveCamera(50,1,.1,100);C.position.z=7;
var G=new THREE.Group();S.add(G);
function wire(g,c,o){return new THREE.Mesh(g,new THREE.MeshBasicMaterial({color:c,wireframe:true,transparent:true,opacity:o}));}
var outer=wire(new THREE.IcosahedronGeometry(1.9,1),0x8b5cf6,.75);G.add(outer);
var mid=wire(new THREE.IcosahedronGeometry(1.2,0),0x22d3ee,.8);G.add(mid);
var core=new THREE.Mesh(new THREE.SphereGeometry(.5,24,24),new THREE.MeshBasicMaterial({color:0xf472b6,transparent:true,opacity:.9}));G.add(core);
function ring(r,c,rx,ry){var m=new THREE.Mesh(new THREE.TorusGeometry(r,.025,8,140),new THREE.MeshBasicMaterial({color:c}));m.rotation.x=rx;m.rotation.y=ry;G.add(m);return m;}
var r1=ring(2.7,0xf472b6,1.2,.3),r2=ring(3.1,0x22d3ee,.4,1.1);
var N=360,pos=new Float32Array(N*3);
for(var i=0;i<N;i++){var u=Math.random()*6.283,v=Math.acos(2*Math.random()-1),r=2.6+Math.random()*2.2;
pos[i*3]=r*Math.sin(v)*Math.cos(u);pos[i*3+1]=r*Math.sin(v)*Math.sin(u);pos[i*3+2]=r*Math.cos(v);}
var pg=new THREE.BufferGeometry();pg.setAttribute('position',new THREE.BufferAttribute(pos,3));
var pts=new THREE.Points(pg,new THREE.PointsMaterial({color:0xc4b5fd,size:.045,transparent:true,opacity:.85}));G.add(pts);
var mx=0,my=0,still=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;
window.addEventListener('pointermove',function(ev){mx=(ev.clientX/innerWidth-.5);my=(ev.clientY/innerHeight-.5);});
function size(){var w=cv.clientWidth,h=cv.clientHeight;R.setSize(w,h,false);C.aspect=w/h;C.updateProjectionMatrix();
if(w<560){G.position.set(1.2,1.5,0);G.scale.setScalar(.62);}else if(w<900){G.position.set(3.5,0,0);G.scale.setScalar(.78);}else{G.position.set(5.3,0,0);G.scale.setScalar(1);}}
window.addEventListener('resize',size);size();
var t=0;function loop(){t+=.01;
outer.rotation.x=t*.5;outer.rotation.y=t*.7;mid.rotation.x=-t*.8;mid.rotation.z=t*.6;
r1.rotation.z=t*.5;r2.rotation.z=-t*.4;pts.rotation.y=t*.12;core.scale.setScalar(1+Math.sin(t*3)*.08);
G.rotation.y+=((mx*.8)-G.rotation.y)*.05;G.rotation.x+=((my*.6)-G.rotation.x)*.05;
R.render(S,C);if(!still)requestAnimationFrame(loop);}
loop();
})();
</script></body></html>"""


# ============================================================================== helpers
def _money(v, cur: str) -> str:
    return "n/a" if v is None else f"{e(str(cur))} {int(round(v)):,}"


def _pill(label: str) -> str:
    cls = "Hard" if label == "Hard to fill" else label
    return f'<span class="pill {e(cls)}">{e(label)}</span>'


def _kpi(label: str, value: str, sub: str = "") -> str:
    return f'<div class="card kpi"><div class="l">{e(label)}</div><div class="v">{value}</div><div class="s">{e(sub)}</div></div>'


def _bars(rows: list[tuple[str, float, str]]) -> str:
    """rows = (label, fraction 0..1, right-hand text)."""
    return "".join(
        f'<div class="bar"><span title="{e(l)}">{e(l)}</span><div class="tr"><div class="fl" style="width:{max(3, min(100, f * 100)):.0f}%"></div></div>'
        f'<span class="c">{e(c)}</span></div>' for l, f, c in rows)


def steps_html() -> str:
    items = [("1", "Ask", "Give a role and a place. Unclear? The agent pauses and asks you."),
             ("2", "Plan", "It drafts a search plan, which you can approve or edit."),
             ("3", "Fetch", "The model calls the jobs API, removes duplicates and widens the search if needed."),
             ("4", "Brief", "Demand, pay and skills are analysed into a brief with confidence tags.")]
    return '<div class="grid steps">' + "".join(
        f'<div class="card"><div class="num">{n}</div><b>{e(t)}</b><span>{e(d)}</span></div>' for n, t, d in items) + "</div>"


# ============================================================================== the brief
def brief_html(b: dict) -> str:
    m, rn = b.get("metrics", {}), b["run_notes"]
    sal, dem = m.get("salary", {}), m.get("demand", {})
    rec, out = b["recommendations"], b["hiring_outlook"]
    cur = sal.get("currency", "")
    h: list[str] = []
    if "MOCK" in rn.get("data_source", ""):
        h.append('<div class="warn"><b>Demo data.</b> These postings are synthetic and are not real market data.</div>')
    h.append(f'<h2 style="margin:6px 0 2px">Talent Market Brief: {e(b["role"])}, {e(b["location"])}</h2>'
             f'<div class="hint">Generated {e(b["generated_on"])}</div>')
    share = sal.get("disclosure_share")
    h.append('<div class="grid">' + _kpi("Postings analysed", f'{rn["postings_analysed"]:,}', f'{rn["postings_fetched"]:,} fetched, {rn["duplicates_removed"]} duplicates removed')
             + _kpi("Median pay / year", _money(sal.get("median"), cur), "from disclosed salaries" if sal.get("median") else "too few postings disclose pay")
             + _kpi("Pay disclosed", f'{round(share * 100)}%' if share is not None else "n/a", f'{sal.get("n_disclosing", 0)} of {sal.get("n_postings", 0)} postings')
             + _kpi("Hiring outlook", _pill(out["rating"]), f'{out["confidence"]} confidence') + "</div>")
    h.append(f'<div class="sec">Summary</div><div class="card note">{e(b["summary"])}</div>')
    h.append(f'<div class="sec">Hiring outlook</div><div class="card note">{_pill(out["rating"])} &nbsp;{e(out["reason"])}</div>')
    h.append('<div class="sec">Insights</div><div class="card">' + "".join(
        f'<div class="ins">{_pill(i["confidence"])}<div class="t">{e(i["statement"])}<div class="n">{i["evidence_postings"]} postings behind this finding</div></div></div>'
        for i in b["insights"]) + "</div>")
    # recommendations
    band = rec.get("salary_band")
    rb = f'<div class="l hint">Suggested job title</div><div class="v" style="font-size:22px;font-weight:800">{e(rec["suggested_title"])}</div>'
    if band:
        span = max(band["high"] - band["low"], 1)
        pos = min(max((band["median"] - band["low"]) / span * 100, 4), 96)
        rb += (f'<div class="hint" style="margin-top:14px">Recommended salary band (per year, {e(band["currency"])}, {band["basis_postings"]} postings with disclosed pay)</div>'
               f'<div class="band"><b style="left:{pos:.0f}%"></b></div><div class="bandl"><span>{_money(band["low"], band["currency"])}</span>'
               f'<span style="color:#fff;font-weight:700">median {_money(band["median"], band["currency"])}</span><span>{_money(band["high"], band["currency"])}</span></div>')
    if rec.get("salary_note"):
        rb += f'<div class="warn">{e(rec["salary_note"])}</div>'
    chips = "".join(f'<span class="chip">{e(s)}</span>' for s in rec["top_skills"]) or '<span class="hint">No skills extracted.</span>'
    rb += f'<div class="hint" style="margin-top:14px">Lead the job description with</div><div class="chips">{chips}</div>'
    h.append(f'<div class="sec">Recommendations</div><div class="card">{rb}</div>')
    # charts
    sk, emp = m.get("skills", [])[:8], dem.get("top_employers", [])[:6]
    cols = []
    if sk:
        cols.append('<div class="card"><b>Most requested skills</b>' + _bars(
            [(s["skill"], s["share"], f'{s["postings"]} ({round(s["share"] * 100)}%)') for s in sk]) + "</div>")
    if emp:
        mx = max(x["postings"] for x in emp)
        cols.append('<div class="card"><b>Top hiring employers</b>' + _bars(
            [(x["employer"], x["postings"] / mx, str(x["postings"])) for x in emp]) + "</div>")
    if cols:
        h.append('<div class="sec">Demand and skills</div><div class="two">' + "".join(cols) + "</div>")
    # run notes
    qa = "".join(f'<li><b>Q:</b> {e(x["question"])}<br><b>A:</b> {e(x["answer"] or "(no answer)")}</li>' for x in rn["questions_and_answers"]) \
        or "<li>None: the request was clear.</li>"
    li = lambda items: "".join(f"<li>{e(x)}</li>" for x in items) or "<li>None</li>"  # noqa: E731
    h.append('<div class="sec">Run notes</div><div class="card note"><ul>'
             f'<li><b>Data source:</b> {e(rn["data_source"])}</li>'
             f'<li><b>Postings:</b> {rn["postings_fetched"]} fetched, {rn["duplicates_removed"]} duplicates removed, {rn["postings_analysed"]} analysed in {rn["batches"]} batch(es); {rn["search_retries"]} search broadening attempt(s)</li>'
             f'<li><b>Clarifying questions asked:</b><ul>{qa}</ul></li>'
             f'<li><b>Assumptions:</b><ul>{li(rn["assumptions"])}</ul></li>'
             f'<li><b>Warnings:</b><ul>{li(rn["warnings"])}</ul></li></ul>'
             '<div class="hint">Confidence: High = 30+ postings behind a finding; Medium = 10-29; Low = fewer than 10. '
             'Lowered one level for samples under 30, early-stopped searches, or pay spread wider than the median.</div></div>')
    return "".join(h)
