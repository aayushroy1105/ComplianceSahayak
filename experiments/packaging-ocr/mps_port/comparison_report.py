"""Summarize checkpoint outputs and render a local visual comparison."""

import argparse
import html
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon

NAMES = {"A":"Original detector + original recognizer", "B":"Updated detector + original recognizer",
         "C":"Original detector + updated recognizer", "D":"Updated detector + updated recognizer"}
NUMERIC = re.compile(r"(?<!\w)\w*[0-9]\w*(?:[./:-]\w+)*", re.UNICODE)


def compare(left,right):
    polygons=[Polygon(b["polygon"]) for b in left], [Polygon(b["polygon"]) for b in right]
    possible=[]
    for i,p in enumerate(polygons[0]):
        for j,q in enumerate(polygons[1]):
            if not p.is_valid or not q.is_valid or not p.intersects(q):
                continue
            overlap=p.intersection(q).area/p.union(q).area
            if overlap>=.5:
                possible.append((overlap,i,j))
    pairs=[]
    used_left,used_right=set(),set()
    for overlap,i,j in sorted(possible,reverse=True):
        if i in used_left or j in used_right:
            continue
        used_left.add(i)
        used_right.add(j)
        before,after=left[i]["text"],right[j]["text"]
        if before!=after:
            pairs.append({"before":i,"after":j,"iou":round(overlap,3),"kind":"modified",
                          "numeric":NUMERIC.findall(before)!=NUMERIC.findall(after)})
        else:
            pairs.append({"before":i,"after":j,"iou":round(overlap,3),"kind":"same","numeric":False})
    for i in range(len(left)):
        if i not in used_left:
            pairs.append({"before":i,"after":None,"kind":"missing","numeric":bool(NUMERIC.search(left[i]["text"]))})
    for j in range(len(right)):
        if j not in used_right:
            pairs.append({"before":None,"after":j,"kind":"new","numeric":bool(NUMERIC.search(right[j]["text"]))})
    return pairs


def distribution(a):
    return {key:round(float(v),4) for key,v in zip(("min","p10","median","p90","max"),
            np.percentile(a,[0,10,50,90,100]))} if a else None


def summarize(data):
    images=data["images"]
    groups={}
    for key,name in NAMES.items():
        runs=[i["results"][key] for i in images]
        counts=[len(r["recognitions"]) for r in runs]
        groups[key]={"name":name,"images":len(images),"detected_quads":sum(len(r["detection_polygons"]) for r in runs),
                     "recognized_regions":sum(counts),"images_with_zero_text":sum(n==0 for n in counts),
                     "recognition_confidence":distribution([b["confidence"] for r in runs for b in r["recognitions"]]),
                     "latency_ms":distribution([r["elapsed_ms"] for r in runs])}
    changes={}
    for key in ("B","C","D"):
        count=Counter()
        affected=Counter()
        for image in images:
            changes_for_image=compare(image["results"]["A"]["recognitions"],image["results"][key]["recognitions"])
            image.setdefault("versus_A",{})[key]=changes_for_image
            tags={v["kind"] for v in changes_for_image}
            affected.update(tags)
            for item in changes_for_image:
                count[item["kind"]]+=1
                if item["numeric"]:
                    count[f"numeric_{item['kind']}"]+=1
        changes[key]={"counts":dict(count),"image_counts":dict(affected)}
    return {"images":len(images),"groups":groups,"vs_A":changes,"cohorts":dict(Counter(i["cohort"] for i in images))}


PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PP-OCRv6 checkpoint comparison</title>
<style>
body{font:15px system-ui;background:#f6f8fa;color:#16202a;margin:1rem auto;padding:0 1rem;max-width:1300px}
h1,h2{margin-bottom:.4em}small{color:#455a69}
nav{display:flex;gap:1rem;align-items:center;flex-wrap:wrap;margin:1rem 0}
select,button{font:inherit;padding:.35em}table{border-collapse:collapse;background:white;width:100%}
th,td{text-align:left;border-bottom:1px solid #d5dfe6;padding:.45em;vertical-align:top}
#visual{display:grid;grid-template-columns:minmax(18rem,2fr) minmax(18rem,3fr);gap:1em}
#frame{position:relative;align-self:start;background:white}#photo{display:block;width:100%;height:auto}#box{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
#rows{max-height:75vh;overflow:auto;background:white}#rows button{text-align:left;width:100%;cursor:pointer;background:white;border:0}
#rows tr.number td{background:#fff4d3}#rows .missing{color:#9b2429}#rows .new{color:#17603b}
#rows td{overflow-wrap:anywhere}.summary{margin:1em 0}.selected td{outline:2px solid #2563eb}
@media (max-width:800px){#visual{grid-template-columns:1fr}}
</style>
<h1>PP-OCRv6 checkpoint comparison</h1>
<p>Diagnostic comparison on non-reserved packaging photos. Text changes and scores are unverified.</p>
<div class="summary">__SUMMARY__</div>
<nav>
<label>Photo <select id="image"></select></label>
<label>Overlay <select id="overlay"></select></label>
<label>Compare against A <select id="variant"></select></label>
<label><input id="numeric" type="checkbox"> Numeric changes only</label>
<label><input id="all" type="checkbox"> Include unchanged matches</label>
<a id="original" target="_blank" rel="noopener">Open full-size original</a>
</nav>
<p id="meta"></p>
<div id="visual"><div id="frame"><img id="photo" alt="Selected original packaging photo"><canvas id="box"></canvas></div>
<section id="rows"><table><thead><tr><th>Change</th><th>A · Original text</th><th id="candidate"></th></tr></thead><tbody id="body"></tbody></table></section></div>
<h2>Read the comparison</h2>
<p>Boxes are paired by polygon overlap of at least 0.50. Highlights identify changed numeric tokens and unpaired regions. Click a text row to locate its box. The overlay selector shows all detected quadrilaterals for each configuration, including boxes with empty recognition.</p>
<script>
const data=__DATA__, names=__NAMES__;
const e=id=>document.getElementById(id);
const ctx=e("box").getContext("2d");
let current=null,focus=null, focusElement=null;
for(const [i,r] of data.images.entries())e("image").add(new Option((r.source.product_name||r.source.id)+" · "+r.source.id,i));
for(const [k,n] of Object.entries(names)){e("overlay").add(new Option(k+" · "+n,k));if(k!=="A")e("variant").add(new Option(k+" · "+n,k));}
e("variant").value="D";
function outline(points,color,width){if(!points?.length)return;ctx.beginPath();ctx.moveTo(...points[0]);for(const p of points.slice(1))ctx.lineTo(...p);ctx.closePath();ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();}
function draw(){if(!current||!e("photo").naturalWidth)return;const [w,h]=current.source.size;
const c=e("box");c.width=Math.round(w*Math.min(1,1300/w));c.height=Math.round(h*c.width/w);
ctx.setTransform(c.width/w,0,0,c.height/h,0,0);
for(const polygon of current.results[e("overlay").value].detection_polygons)outline(polygon,"rgba(3,132,234,.78)",Math.max(2,w/650));
if(focus){outline(focus[0],"#ef293d",Math.max(4,w/290));outline(focus[1],"#ff9800",Math.max(3,w/330));}}
function display(){
  const k=e("variant").value;const a=current.results.A.recognitions,b=current.results[k].recognitions;
  e("candidate").textContent=k+" · "+names[k];e("body").replaceChildren();
  const rows=current.versus_A[k].slice().sort((x,y)=>Number(y.numeric)-Number(x.numeric));
  for(const item of rows){
    if(e("numeric").checked&&!item.numeric||!e("all").checked&&item.kind==="same")continue;
    const tr=document.createElement("tr"), l=item.before===null?null:a[item.before],r=item.after===null?null:b[item.after];
    if(item.numeric)tr.classList.add("number");
    const state=tr.insertCell();state.textContent=item.kind;state.className=item.kind;
    for(const box of [l,r]){const td=tr.insertCell();if(!box){td.textContent="—";continue;}
      const click=document.createElement("button");click.textContent=box.text+" · "+box.confidence.toFixed(3);
      click.onclick=()=>{focus=[l?.polygon,r?.polygon];focusElement?.classList.remove("selected");focusElement=tr;
      tr.classList.add("selected");draw();};td.append(click);}
    e("body").append(tr);
  }
}
function open(){current=data.images[Number(e("image").value)];focus=null;focusElement=null;
  e("photo").src=current.image;e("original").href=current.image;
  e("meta").replaceChildren(document.createTextNode([current.source.id,current.source.brand,current.source.attribution,
    ...Object.entries(current.results).map(([k,r])=>k+": "+r.detection_polygons.length+" boxes / "+r.recognitions.length+" text / "+r.elapsed_ms.toFixed(1)+" ms")].filter(Boolean).join(" · ")));
  const link=document.createElement("a");link.href=current.source.url;link.textContent=" Source photo";link.target="_blank";link.rel="noopener";e("meta").append(link);
  display();draw();}
e("photo").onload=draw;e("image").onchange=open;e("overlay").onchange=draw;
e("variant").onchange=()=>{focus=null;display();draw();};
e("numeric").onchange=display;e("all").onchange=display;open();
</script></html>
"""


def render(folder):
    path=folder/"outputs.json"
    data=json.loads(path.read_text())
    summary=summarize(data)
    rows=[]
    for k,values in summary["groups"].items():
        confidence=values["recognition_confidence"]
        latency=values["latency_ms"]
        cells=(k,NAMES[k],values["detected_quads"],values["recognized_regions"],
               confidence["median"] if confidence else "—",latency["median"],latency["p90"],
               values["images_with_zero_text"])
        rows.append("<tr>"+"".join(f"<td>{html.escape(str(c))}</td>" for c in cells)+"</tr>")
    table=("<table><tr><th>Run</th><th>Model pair</th><th>Detected boxes</th><th>Recognized</th>"
           "<th>Median text confidence</th><th>Median ms</th><th>P90 ms</th><th>Blank photos</th></tr>"
           +"".join(rows)+"</table>")
    with (folder/"metrics.json").open("x") as file:
        json.dump(summary,file,indent=2)
    embedded=json.dumps(data,ensure_ascii=False).replace("<","\\u003c")
    with (folder/"index.html").open("x") as file:
        file.write(PAGE.replace("__SUMMARY__",table).replace("__NAMES__",json.dumps(NAMES)).replace("__DATA__",embedded))
    print(json.dumps(summary),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    render(cli.parse_args().folder)
