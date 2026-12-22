"""Build the evaluation-only queue from immutable four-way inference outputs."""

import hashlib
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from comparison_report import summarize

PORT=Path(__file__).resolve().parents[1]
RAW=PORT/".local/four-way-evaluation/outputs.json"

PATTERNS = {
    "price_or_currency":r"₹|\b(?:rs\.?|mrp|rupees?|unit price)\b",
    "manufacturing_or_packing":r"\b(?:mfg|manufactur\w+|pkd|packed on)\b",
    "expiry_or_use_by":r"\b(?:expir\w*|use by|best before)\b",
    "currency_symbol":r"[₹$€£]|\brupees?\b",
    "date":r"\b(?:mfg|manufactur\w+|expir\w*|use by|best before|pkd|packed on)\b|\d{1,4}[./-]\d{1,2}[./-]\d{2,4}",
    "batch_or_lot":r"\b(?:batch|lot)\b|\b(?=\w*[A-Z])(?=\w*\d)[A-Z0-9]{5,}\b",
    "quantity_or_unit":r"\b(?:net wt|net quantity|quantity)\b|\d\s*(?:kg|gm|mg|ml|[gl])\b",
    "telephone":r"\b(?:phone|tel|customer care|consumer care)\b|\+\d{1,3}[ -]?\d{5,}",
    "decimal_or_separator":r"\d[.,/:-]\d",
    "punctuation_or_unit_marker":r"[₹%]|\b(?:rs|mrp)[.:]|\d[.,/:-]\d",
}


def task_flags(task):
    texts=" ".join(str(item.get("text") or "") for item in task["predictions"].values() if item)
    return [flag for flag,pattern in PATTERNS.items() if re.search(pattern,texts,re.IGNORECASE)]


def review_tasks(image):
    results=image["results"]
    original=results["A"]["recognitions"]
    tasks=[{"id":f"A-{i}","points":box["polygon"],"predictions":{"A":box},
            "events":[]} for i,box in enumerate(original)]
    for key,comparisons in image["versus_A"].items():
        for c in comparisons:
            src,dst=c["before"],c["after"]
            box=results[key]["recognitions"][dst] if dst is not None else None
            if src is None:
                task={"id":f"{key}-new-{dst}","points":box["polygon"],"predictions":{},"events":[]}
                tasks.append(task)
            else:
                task=tasks[src]
            task["predictions"][key]=box
            if c["kind"]!="same":
                task["events"].append({"configuration":key,"kind":c["kind"],"numeric":c["numeric"]})
    # Retain raw boxes even where CTC emitted no transcription. Group identical boxes across pairs.
    undecoded={}
    for key,result in results.items():
        recognized={tuple(map(tuple,r["polygon"])) for r in result["recognitions"]}
        for poly in result["detection_polygons"]:
            shape=tuple(map(tuple,poly))
            if shape not in recognized:
                task=undecoded.setdefault(shape,{"id":f"raw-{len(undecoded)}","points":poly,"predictions":{},"events":[]})
                task["predictions"][key]={"polygon":poly,"text":"","confidence":None}
                task["events"].append({"configuration":key,"kind":"detected_without_text","numeric":False})
    tasks.extend(undecoded.values())
    for t in tasks:
        t["flags"]=task_flags(t)
        if t["events"]:
            # Nearby label text is a review cue only, especially when the value has its own box.
            x,y=zip(*t["points"])
            h=max(1,max(y)-min(y))
            neighbors=[r for r in original if r["bbox"][2]<=min(x)+h
                       and abs((r["bbox"][1]+r["bbox"][3]-min(y)-max(y))/2)<h
                       and min(x)-r["bbox"][2]<8*h]
            for r in neighbors:
                for flag in task_flags({"predictions":{"A":r}}):
                    if flag not in t["flags"]:
                        t["flags"].append(flag)
        t["numeric_d_change"]=any(e["configuration"]=="D" and e["kind"]=="modified" and e["numeric"] for e in t["events"])
    def order(t):
        change=any(e["kind"]!="detected_without_text" for e in t["events"])
        return (not t["numeric_d_change"],not change,not bool(t["events"]),t["id"])
    return sorted(tasks,key=order)


def build(out):
    doc=json.loads(RAW.read_text())
    summarize(doc)
    spot_path=RAW.with_name("spot-checks.json")
    raw_digest=hashlib.sha256(RAW.read_bytes()).hexdigest()
    spots=json.loads(spot_path.read_text())
    out.mkdir(parents=True,exist_ok=False)
    images=[]
    for image in doc["images"]:
        source=image["source"]
        orig=(RAW.parent/image["image"]).resolve(strict=True)
        if hashlib.sha256(orig.read_bytes()).hexdigest()!=source["sha256"]:
            raise ValueError(f"Changed source image: {source['id']}")
        rows=review_tasks(image)
        for spot in spots:
            if spot["image_id"]!=source["id"]:
                continue
            for task in rows:
                if task["predictions"].get("A")==spot["outputs"]["A"]:
                    task["unverified_note"]=spot["note"]
                    break
        images.append({"id":source["id"],"source":source,"path":os.path.relpath(orig,out),
                       "role":"INDEPENDENT_EVALUATION_ONLY","tasks":rows})
    numeric=sum(t["numeric_d_change"] for image in images for t in image["tasks"])
    assert len(images)==15 and numeric==93
    queue={"schema":1,"role":"INDEPENDENT_EVALUATION_ONLY","source_outputs_sha256":raw_digest,
           "image_count":len(images),"d_numeric_changed_regions":numeric,"images":images}
    (out/"queue.json").write_text(json.dumps(queue,ensure_ascii=False,indent=2)+"\n")
    (out/"verified.json").write_text(json.dumps({"role":queue["role"],"images":[]},indent=2)+"\n")
    reuse={"decisions":[{"image_id":r["id"],"image_sha256":r["source"]["sha256"],
                         "status":"REVIEW_REQUIRED","basis":None,"evidence":None,"reviewer":None,"reviewed_at":None}
                        for r in images]}
    (out/"reuse-decisions.json").write_text(json.dumps(reuse,indent=2)+"\n")
    templates=Path(__file__).resolve().parent
    page=(templates/"review.html").read_text()
    embedded=json.dumps(queue,ensure_ascii=False).replace("<","\\u003c")
    (out/"index.html").write_text(page.replace("/* QUEUE */",embedded))
    print(f"{len(images)} eval-only photos, {numeric} D numeric changes, {sum(len(i['tasks']) for i in images)} review prompts")


if __name__=="__main__":
    build(Path(sys.argv[1]).resolve())
