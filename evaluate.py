import csv,json,statistics,time,tempfile
from pathlib import Path
from relay import CRM
from qualify import classifier,Facts,PROMPT,REPAIR,VERSION

def payload(row):
    c={"email":"demo"+row["person"]+"@example.org"} if row["person"] else {}
    p={"event_id":row["id"]}
    if row["source"]=="ig":
        return p|{"sender":c|{"id":"ig"+row["person"]},"dm":row["message"]}
    return p|{"form":c|{"message":row["message"]}}

routes={"meeting":"Meeting requested","follow":"Follow-up sent","review":"Human review",
        "park":"Parked","optout":"Opted out"}
labels=["Hot","Warm","Cold"]
def run(mode,folder):
    crm=CRM(folder+"/"+mode+".db",mode)
    classifier(mode)
    rows=list(csv.DictReader(open("leads.csv",encoding="utf8")))
    results=[]
    users={}
    matrix=[[0]*3 for _ in labels]
    for i,row in enumerate(rows,1):
        p=payload(row)
        t=time.perf_counter()
        r=crm.process(p)
        ms=(time.perf_counter()-t)*1000
        matrix[labels.index(row["tier"])][labels.index(r["score"])]+=1
        wrong=[k for k in ("need","budget","timeline","decision_maker","company","location")
               if (r["fields"][k] or "")!=row[k]]
        duplicate=row["group"]=="duplicate"
        ok=(users.get(row["person"])==r["id"] and not r["message"] and
            bool(r.get("replay"))==(i==24)) if duplicate else None
        users[row["person"]]=r["id"]
        results.append(dict(case=i,expected=row["tier"],actual=r["score"],fields=r["fields"],
            wrong=wrong,route=r["status"],correct_route=r["status"]==routes[row["route"]],
            duplicate_ok=ok,ms=round(ms,3)))
    crm.db.close()
    n=len(rows)
    times=sorted(x["ms"] for x in results)
    return dict(model=mode,accuracy=sum(matrix[i][i] for i in range(3))/n,matrix=matrix,
        precision=[matrix[i][i]/max(1,sum(r[i] for r in matrix)) for i in range(3)],
        recall=[matrix[i][i]/max(1,sum(matrix[i])) for i in range(3)],
        fields=1-sum(len(x["wrong"]) for x in results)/(6*n),
        routing=sum(x["correct_route"] for x in results)/n,
        duplicates=sum(x["duplicate_ok"] is True for x in results)/3,
        mean_ms=statistics.mean(times),p95_ms=times[int(.95*n)],api_usd=0,results=results)

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        runs=[run(m,folder) for m in ("bayes","nearest")]
    Path("results.json").write_text(json.dumps(runs,indent=2))
    Path("prompts.json").write_text(json.dumps(dict(version=VERSION,system=PROMPT,repair=REPAIR,schema=Facts.model_json_schema()),indent=2))
    lines=["# Evaluation • Relay","", "36 synthetic events including three repeat cases. Both models use the same examples and evidence rules. Each runs against a fresh SQLite file with a simulated outbox. Training and imports excluded. Latency includes storage. API cost is zero locally, excluding compute. No live LLM calls.","",
        "Model | Accuracy | Hot recall | Fields | Routes | Duplicates | Mean ms | P95 ms | API USD / event","---|---:|---:|---:|---:|---:|---:|---:|---:"]
    for a in runs:
        lines.append("{model} | {accuracy:.1%} | {recall[0]:.1%} | {fields:.1%} | {routing:.1%} | {duplicates:.1%} | {mean_ms:.2f} | {p95_ms:.2f} | 0".format(**a))
    for a in runs:
        lines+=["","## "+a["model"],"","Actual ↓ / predicted → | Hot | Warm | Cold | Precision | Recall","---|---:|---:|---:|---:|---:"]
        for i,k in enumerate(labels):
            lines.append(f"{k} | "+" | ".join(map(str,a["matrix"][i]))+f' | {a["precision"][i]:.1%} | {a["recall"][i]:.1%}')
        lines+=["","### Exceptions by CSV data row",""]
        for x in a["results"]:
            if x["wrong"] or x["actual"]!=x["expected"] or not x["correct_route"]:
                lines.append(f'- {x["case"]}. Expected {x["expected"]}, got {x["actual"]}. Route {x["route"]}. Field mismatches {x["wrong"]}')
    lines+=["","## Interpretation","",Path("analysis.md").read_text()]
    Path("REPORT.md").write_text("\n".join(lines))
