"""Validate human adjudication and score all four immutable OCR outputs."""

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment
from shapely.geometry import Polygon

NUMERIC = re.compile(r"(?<!\w)[₹$€£]?[\w]*\d[\w]*(?:[./,:-]\w+)*%?",re.UNICODE)
FIELDS = {"MRP","MANUFACTURING_DATE","EXPIRY_DATE","QUANTITY","BATCH_LOT","UNIT_SALE_PRICE","TELEPHONE"}


def signed(row):
    return isinstance(row.get("reviewer"),str) and row["reviewer"].strip() and bool(
        datetime.fromisoformat(row.get("reviewed_at","").replace("Z","+00:00")).tzinfo)


def validate_panel(panel, image):
    if not panel.get("complete_full_image"):
        raise ValueError("A reviewer must complete full-image adjudication")
    if panel["image_id"]!=image["id"] or panel["image_sha256"]!=image["source"]["sha256"] or not signed(panel):
        raise ValueError("Panel identity, reviewer or timestamp does not match")
    expected={t["id"] for t in image["tasks"]}
    entries={x["id"]:x for x in panel["entries"]}
    if len(entries)!=len(panel["entries"]) or not expected<=entries.keys():
        raise ValueError("Missing or duplicated review decisions")
    w,h=image["source"]["size"]
    regions={}
    fields=defaultdict(list)
    for ident,row in entries.items():
        action=row.get("action")
        if not signed(row) or not (ident in expected or ident.startswith("manual-")):
            raise ValueError(f"Invalid review identity: {ident}")
        if action in {"rejected","represented"}:
            if ident not in expected:
                raise ValueError("Only model prompts can be rejected or linked")
            if action=="represented" and entries.get(row.get("represented_by"),{}).get("action") not in {"readable","illegible"}:
                raise ValueError(f"Missing adjudicated region for {ident}")
            continue
        if action not in {"readable","illegible"}:
            raise ValueError(f"Unresolved region {ident}")
        points=row["points"]
        poly=Polygon(points)
        if not poly.is_valid or not poly.area or any(not (0<=x<w and 0<=y<h) for x,y in points):
            raise ValueError(f"Invalid source polygon on {ident}")
        text=row["text"]
        if (action=="readable" and not text.strip()) or (action=="illegible" and text):
            raise ValueError(f"Invalid exact transcription on {ident}")
        regions[ident]={"id":ident,"points":points,"text":text,"legibility":action,
                        "reviewer":row["reviewer"],"reviewed_at":row["reviewed_at"],
                        "source_prompt":ident if ident in expected else None}
        if kind:=row.get("field"):
            order=row.get("field_order")
            if action!="readable" or kind not in FIELDS or not row.get("field_id") or not isinstance(order,int) or order<1:
                raise ValueError(f"Invalid field grouping on {ident}")
            fields[kind,row["field_id"]].append((order,ident))
    if not regions:
        raise ValueError("The panel has no verified text regions")
    # Model disagreements around identical geometry must not become two ground-truth instances.
    polygons={ident:Polygon(row["points"]) for ident,row in regions.items()}
    for i,(left,p) in enumerate(polygons.items()):
        for right,q in list(polygons.items())[i+1:]:
            if overlap(p,q)>=.85:
                raise ValueError(f"Near-identical reference polygons: {left}, {right}. Link duplicate prompts instead.")
    grouped=[]
    for (kind,ident),items in fields.items():
        if len({order for order,_ in items})!=len(items):
            raise ValueError(f"Duplicate reading order for {kind} {ident}")
        grouped.append({"kind":kind,"field_id":ident,"region_ids":[r for _,r in sorted(items)]})
    return {"image_id":image["id"],"role":image["role"],"source":image["source"],
            "reviewer":panel["reviewer"],"reviewed_at":panel["reviewed_at"],
            "annotation_status":"HUMAN_VERIFIED","regions":list(regions.values()),
            "fields":grouped,"review_decisions":panel["entries"]}


def overlap(p,q):
    if not p.is_valid or not q.is_valid or not p.intersects(q):
        return 0.
    area=p.union(q).area
    return p.intersection(q).area/area if area else 0.


def assign(reference,predictions):
    scores=np.zeros((len(reference),len(predictions)))
    # Maximize matches before IoU so a strong single overlap cannot hide two valid matches.
    bonus=min(scores.shape)+1
    for i,p in enumerate(reference):
        for j,q in enumerate(predictions):
            iou=overlap(p,q)
            if iou>=.5:
                scores[i,j]=bonus+iou
    return {i:j for i,j in zip(*linear_sum_assignment(scores,maximize=True)) if scores[i,j]>0}


def distance(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        current=[i]
        for j,y in enumerate(b,1):
            current.append(min(prev[j]+1,current[-1]+1,prev[j-1]+(x!=y)))
        prev=current
    return prev[-1]


def numeric_exact(a,b):
    # Align the tokens without coercing numerals, signs, separators or currency symbols.
    a,b=NUMERIC.findall(a),NUMERIC.findall(b)
    previous=[(j,0) for j in range(len(b)+1)]
    for i,x in enumerate(a,1):
        current=[(i,0)]
        for j,y in enumerate(b,1):
            c,n=previous[j-1]
            current.append(min((previous[j][0]+1,previous[j][1]),(current[-1][0]+1,current[-1][1]),
                               (c+(x!=y),n-(x==y))))
        previous=current
    # Report insertions in addition to reference-token accuracy.
    return -previous[-1][1],len(a),len(b)


def normalized(s):
    return " ".join(unicodedata.normalize("NFC",s).split())


def score_image(truth,result):
    refs=truth["regions"]
    polys=[Polygon(r["points"]) for r in refs]
    raw=[Polygon(x) for x in result["detection_polygons"]]
    det=assign(polys,raw)
    visible=[r for r in refs if r["legibility"]=="readable"]
    prediction=result["recognitions"]
    prediction_polys=[Polygon(r["polygon"]) for r in prediction]
    readable_matches=assign([Polygon(r["points"]) for r in visible],prediction_polys)
    unused=[i for i in range(len(prediction)) if i not in readable_matches.values()]
    ignored=[poly for r,poly in zip(refs,polys) if r["legibility"]=="illegible"]
    ignored_predictions=set(assign(ignored,[prediction_polys[i] for i in unused]).values())
    parasitic=[normalized(prediction[i]["text"]) for pos,i in enumerate(unused) if pos not in ignored_predictions]
    labels={r["id"]:normalized(r["text"]) for r in visible}
    guesses={r["id"]:normalized(prediction[readable_matches[i]]["text"]) if i in readable_matches else ""
             for i,r in enumerate(visible)}
    pairs=[(value,guesses[ident]) for ident,value in labels.items()]+[("",s) for s in parasitic]
    numeric=[numeric_exact(a,b) for a,b in pairs]
    field_total,field_correct=Counter(),Counter()
    for field in truth["fields"]:
        key=field["kind"]
        a=" ".join(labels[i] for i in field["region_ids"])
        b=" ".join(guesses[i] for i in field["region_ids"])
        field_total[key]+=1
        field_correct[key]+=a==b
    return {"det_tp":len(det),"det_fp":len(raw)-len(det),"det_fn":len(refs)-len(det),
            "char_edits":sum(distance(a,b) for a,b in pairs),"characters":sum(len(a) for a,_ in pairs),
            "word_edits":sum(distance(a.split(),b.split()) for a,b in pairs),
            "words":sum(len(a.split()) for a,_ in pairs),
            "numeric_correct":{"all":sum(r[0] for r in numeric)},"numeric_total":{"all":sum(r[1] for r in numeric)},
            "numeric_emitted":{"all":sum(r[2] for r in numeric)},
            "field_correct":dict(field_correct),"field_total":dict(field_total),"elapsed_ms":result["elapsed_ms"]}


def aggregate(rows):
    scalar=("det_tp","det_fp","det_fn","char_edits","characters","word_edits","words")
    out={key:sum(r[key] for r in rows) for key in scalar}
    for key in ("numeric_correct","numeric_total","numeric_emitted","field_correct","field_total"):
        counts=Counter()
        for row in rows:
            counts.update(row[key])
        out[key]=dict(counts)
    ratio=lambda n,d:n/d if d else None
    out.update(precision=ratio(out["det_tp"],out["det_tp"]+out["det_fp"]),
               recall=ratio(out["det_tp"],out["det_tp"]+out["det_fn"]),
               cer=ratio(out["char_edits"],out["characters"]),wer=ratio(out["word_edits"],out["words"]),
               exact_numeric_accuracy=ratio(out["numeric_correct"].get("all",0),out["numeric_total"].get("all",0)),
               exact_numeric_precision=ratio(out["numeric_correct"].get("all",0),out["numeric_emitted"].get("all",0)),
               field_accuracy={k:ratio(out["field_correct"].get(k,0),v) for k,v in out["field_total"].items()},
               latency_ms={"median":float(np.median([r["elapsed_ms"] for r in rows])),
                           "p90":float(np.percentile([r["elapsed_ms"] for r in rows],90))})
    return out


def run(args):
    queue=json.loads(args.queue.read_text())
    reference=json.loads(args.outputs.read_text())
    output_hash=hashlib.sha256(args.outputs.read_bytes()).hexdigest()
    if output_hash!=queue["source_outputs_sha256"] or queue["role"]!="INDEPENDENT_EVALUATION_ONLY":
        raise ValueError("Queue and original comparison outputs do not match")
    packets=json.loads(args.review.read_text())
    if packets["role"]!=queue["role"] or packets["source_outputs_sha256"]!=output_hash:
        raise ValueError("Human export is for a different comparison cohort")
    panels={r["image_id"]:r for r in packets["panels"]}
    images={im["id"]:im for im in queue["images"]}
    raw={im["source"]["id"]:im for im in reference["images"]}
    if len(panels)!=len(packets["panels"]) or panels.keys()!=images.keys() or raw.keys()!=images.keys() or len(images)!=15:
        raise ValueError("Provide one complete adjudication for each of the 15 photos")
    reuse={r["image_id"]:r for r in json.loads(args.reuse.read_text())["decisions"]}
    verified=[]
    details={}
    products=defaultdict(list)
    for ident,image in images.items():
        path=(args.queue.parent/image["path"]).resolve(strict=True)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=image["source"]["sha256"]:
            raise ValueError(f"Original source digest changed for {ident}")
        truth=validate_panel(panels[ident], image)
        rights=reuse[ident]
        if rights["image_sha256"]!=image["source"]["sha256"]:
            raise ValueError("Image reuse record has the wrong source checksum")
        if rights["status"] not in {"REVIEW_REQUIRED","APPROVED","REJECTED"}:
            raise ValueError("Unknown reuse decision")
        if rights["status"]=="APPROVED" and (not signed(rights) or not rights["basis"] or not rights["evidence"]):
            raise ValueError("An approval requires reviewer, date, evidence and basis")
        truth["reuse_decision"]=rights
        verified.append(truth)
        details[ident]={k:score_image(truth,raw[ident]["results"][k]) for k in "ABCD"}
        products[image["source"]["product_id"]].append(ident)
    groups={k:aggregate([image[k] for image in details.values()]) for k in "ABCD"}
    product_metrics={p:{k:aggregate([details[i][k] for i in ids]) for k in "ABCD"} for p,ids in products.items()}
    per_image={i:{k:aggregate([v]) for k,v in records.items()} for i,records in details.items()}
    args.output.mkdir(parents=True,exist_ok=False)
    for name,data in (
        ("verified.json",{"role":queue["role"],"source_outputs_sha256":output_hash,"images":verified}),
        ("scores.json",{"source_outputs_sha256":output_hash,"overall":groups,"per_image":per_image,"per_product":product_metrics})
    ):
        (args.output/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("queue","outputs","review","reuse","output"):
        cli.add_argument(name,type=Path)
    run(cli.parse_args())
