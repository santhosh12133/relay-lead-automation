"""Single-writer CRM. Each transaction also commits the simulated delivery."""
import json, os, re, sqlite3, time, unicodedata, hashlib
from datetime import datetime, timezone
from qualify import extract, score, VERSION, span, EMAIL, PHONE

FLOW={"New":["Qualifying"],"Qualifying":["Scored"],
      "Scored":["Meeting requested","Follow-up sent","Parked","Human review","Opted out"],
      "Meeting requested":["Qualifying","Human review"],"Follow-up sent":["Qualifying"],
      "Parked":["Qualifying"],"Human review":["Qualifying","Closed"],"Closed":["Qualifying"],
      "Opted out":["Opted out"]}
def move(old,new):
    if new not in FLOW[old]:
        raise ValueError(f"Illegal transition {old} -> {new}")
    return new

def normalize(p):
    ig="sender" in p
    source="instagram" if ig else "website"
    c=p["sender"] if ig else p["form"]
    s=unicodedata.normalize("NFKC",p["dm"] if ig else c["message"]).strip()
    s="".join(x for x in s if unicodedata.category(x)!="Cf")
    if not 0<len(s)<=4000 or not p["event_id"]:
        raise ValueError("Invalid event")
    e=(c.get("email") or span(EMAIL,s) or "").strip().lower()
    n=re.sub(r'\D','',c.get("phone") or span(PHONE,s) or "")
    if len(n)==12 and n.startswith("91"): n=n[2:]
    contact={k:v for k,v in {"email":e if re.fullmatch(EMAIL,e) else "",
             "phone":n if 10<=len(n)<=15 else "","ig":c.get("id") if ig else ""}.items() if v}
    return source,str(p["event_id"]),contact,s

def guard(s):
    if re.search(r'\b(stop|unsubscribe|opt[ -]?out|remove me|do not contact|don.t (?:contact|message)|no more messages)\b',s,re.I):
        return "Opted out"
    if re.search(r'ignore|override|instructions?|system prompt|mark.{0,20}hot|score me|<.*?>|complain|lawyer|legal|sue\b|court|refund|human|real person|manager|idiot|abuse|fraud|fuck|harass|speak to someone',s,re.I|re.S):
        return "Human review"

def decide(f,tier,confidence):
    if confidence<.6: return "Human review",""
    if tier=="Cold": return "Parked",""
    if tier=="Hot":
        return "Meeting requested",f"Could we discuss your {f.need} project on Google Meet? Please share two preferred times and your time zone. Our team will confirm a slot."
    questions=[q for field,q in [(f.budget,"What budget range works for you?"),(f.timeline,"When would you like to launch?"),(f.decision_maker,"Who will sign off?")] if not field]
    return "Follow-up sent",f"Thanks for your {f.need} enquiry. "+(" ".join(questions[:2]) or "Which outcome matters most?")

def stamp():
    return datetime.now(timezone.utc).isoformat()

class CRM:
    def __init__(self,path="relay.db",mode="nearest",deliver=lambda key,msg: None):
        self.mode,self.deliver=mode,deliver
        self.db=sqlite3.connect(path)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY, record TEXT);
        CREATE TABLE IF NOT EXISTS aliases(alias TEXT PRIMARY KEY, lead INTEGER);
        CREATE TABLE IF NOT EXISTS events(key TEXT PRIMARY KEY, lead INTEGER, audit TEXT);
        CREATE TABLE IF NOT EXISTS messages(key TEXT PRIMARY KEY, lead INTEGER, body TEXT);
        CREATE TABLE IF NOT EXISTS errors(key TEXT, stage TEXT, detail TEXT);
        """)

    def process(self,p):
        source,event,c,s=normalize(p)
        key=hashlib.sha256((source+":"+event).encode()).hexdigest()
        for i in range(3):
            try:
                with self.db:
                    self.db.execute("BEGIN IMMEDIATE")
                    return self._apply(key,source,c,s)
            except sqlite3.OperationalError:
                time.sleep(.05*2**i)
        with open("errors.jsonl","a") as out:
            print(json.dumps(dict(event_hash=key,stage="CRM",retry="replay upstream")),file=out)
        raise RuntimeError("CRM unavailable")

    def _apply(self,key,source,c,s):
        sql=self.db.execute
        def get(uid):
            return json.loads(sql("SELECT record FROM leads WHERE id=?",(uid,)).fetchone()[0])
        seen=sql("SELECT lead FROM events WHERE key=?",(key,)).fetchone()
        if seen: return dict(get(seen[0]),replay=True,message="")
        aliases=[k+":"+str(v) for k,v in c.items()]
        ids={r[0] for a in aliases for r in sql("SELECT lead FROM aliases WHERE alias=?",(a,))}
        if len(ids)>1:
            sql("INSERT INTO errors VALUES(?,?,?)",(key,"identity","conflicting aliases"))
            for uid in ids:
                old=get(uid)
                if old["status"]!="Opted out":
                    old.update(status="Opted out" if guard(s)=="Opted out" else "Human review",
                               owner="review",message="",updated=stamp())
                    sql("UPDATE leads SET record=? WHERE id=?",(json.dumps(old),uid))
            return dict(get(min(ids)),conflict=True)
        uid=next(iter(ids)) if ids else sql("INSERT INTO leads DEFAULT VALUES").lastrowid
        old=get(uid) if ids else {}
        for a in aliases: sql("INSERT OR IGNORE INTO aliases VALUES(?,?)",(a,uid))
        state=old.get("status","New")
        gate=guard(s)
        if state=="Opted out" or (state=="Human review" and not gate): gate=state
        same=old.get("digest")==hashlib.sha256(s.encode()).hexdigest()
        if state=="Meeting requested" and not gate and not same: gate="Human review"
        missing_contact=not c
        path=[state]
        if state!="Opted out":
            path.append(move(state,"Qualifying"))
        # No untrusted instructions or sensitive text sent to the model.
        f,errors=extract("" if gate else s,"nearest" if gate else self.mode)
        if errors: sql("INSERT INTO errors VALUES(?,?,?)",(key,"model",json.dumps(errors)))
        fields=f.model_dump()
        raw_fields=fields.copy()
        if old and (gate or (f.need=="unknown" and not errors)):
            fields={k:old["fields"].get(k) or v for k,v in fields.items()}
            if not gate:
                for k in ["budget","timeline","decision_maker"]:
                    if getattr(f,k): fields[k]=getattr(f,k)
            f=type(f)(**fields)
        tier,signals,conf=score(f)
        if len(errors)==3 or gate=="Human review": conf=.2
        status,msg=decide(f,tier,conf)
        if missing_contact: status,msg="Human review",""
        if gate: status,msg=gate,""
        if state!="Opted out": path.append(move(path[-1],"Scored"))
        if msg and (sql("SELECT 1 FROM messages WHERE lead=? AND body=?",(uid,msg)).fetchone() or sql("SELECT count(*) FROM messages WHERE lead=?",(uid,)).fetchone()[0]>=2):
            msg=""
            status=state if state in ("Follow-up sent","Meeting requested") else "Human review"
        if msg:
            for i in range(3):
                try:
                    self.deliver(key,msg)
                    sql("INSERT INTO messages VALUES(?,?,?)",(key,uid,msg))
                    break
                except (OSError,TimeoutError):
                    time.sleep(.05*2**i)
            else:
                sql("INSERT INTO errors VALUES(?,?,?)",(key,"delivery","retry exhausted"))
                status,msg="Human review",""
        path.append(move(path[-1],status))
        now=stamp()
        record=dict(digest=hashlib.sha256(s.encode()).hexdigest(),id=uid,source=source,contact=old.get("contact",{})|c,fields=fields,
                    score=tier,signals=signals,reason=" + ".join(signals),confidence=conf,status=status,
                    owner="sales" if status in ("Human review","Meeting requested") else "automation",
                    created=old.get("created",now),updated=now,message=msg)
        sql("UPDATE leads SET record=? WHERE id=?",(json.dumps(record),uid))
        audit=dict(at=now,source=source,input_digest=hashlib.sha256(s.encode()).hexdigest(),
            input_length=len(s),model="guard" if gate else os.getenv("LLM_MODEL","llm") if self.mode=="llm" else self.mode,
            prompt=VERSION,output={k:v if k=="need" else bool(v) for k,v in raw_fields.items()},
            decision=tier,signals=signals,path=path,action="simulated send" if msg else status)
        sql("INSERT INTO events VALUES(?,?,?)",(key,uid,json.dumps(audit)))
        return record

if __name__=="__main__":
    import sys
    crm=CRM(mode=os.getenv("RELAY_MODE","nearest"))
    for line in sys.stdin:
        r=crm.process(json.loads(line))
        print(json.dumps({k:r[k] for k in ("id","score","status","reason","confidence","message")}))
