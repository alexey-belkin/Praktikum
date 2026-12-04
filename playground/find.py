"""Access the webinar corpus through the search mode chosen by the user."""
import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import secrets
import sqlite3
import sys
import unicodedata
from urllib.parse import unquote

sys.dont_write_bytecode=True
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
from searchkit.engine import INDEX,ROOT,ensure_vector_runtime,hybrid,lexical

ROOT_MAP="catalog/map/ROOT.md"
TRACE=ROOT/"work"/".runs.sqlite3"

def public(value):
    print(json.dumps(value,ensure_ascii=False,indent=2))

def trace_db():
    TRACE.parent.mkdir(exist_ok=True)
    db=sqlite3.connect(TRACE)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,mode TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS grants(run TEXT,path TEXT,PRIMARY KEY(run,path));
    CREATE TABLE IF NOT EXISTS actions(id INTEGER PRIMARY KEY,run TEXT,stamp TEXT,op TEXT,data TEXT);
    """)
    return db

def log(db,run,op,data):
    db.execute("INSERT INTO actions(run,stamp,op,data) VALUES(?,?,?,?)",
        (run,datetime.now(timezone.utc).isoformat(),op,json.dumps(data,ensure_ascii=False)))

def grant(db,run,paths):
    db.executemany("INSERT OR IGNORE INTO grants VALUES(?,?)",[(run,p) for p in paths])

def source_or_map(path):
    try:
        rel=path.resolve().relative_to(ROOT)
    except ValueError:
        return None
    if path.suffix==".md" and (rel.parts[:1] in (("files",),("wiki",)) or rel.parts[:2]==("catalog","map")) and path.is_file():
        return unicodedata.normalize("NFC",rel.as_posix())
    return None

def links_from(path,body):
    paths=[]
    for raw in re.findall(r'(?<!!)\[[^\]\n]+\]\(([^)\n]+)\)',body):
        target=unquote(raw.strip("<>").partition("#")[0])
        if target and "://" not in target:
            dest=source_or_map(path.parent/target)
            if dest and dest not in paths: paths.append(dest)
    return paths

def read_one(db,args,mode):
    requested=unicodedata.normalize("NFC",args.path)
    if not db.execute("SELECT 1 FROM grants WHERE run=? AND path=?",(args.run,requested)).fetchone():
        raise ValueError("Этот путь ещё не выдан текущему прогону.")
    p=ROOT/requested
    if source_or_map(p)!=requested: raise ValueError("Неподдерживаемый путь.")
    lines=p.read_text(encoding="utf-8").splitlines()
    start=args.line
    if start<1 or start>len(lines): raise ValueError("Строка вне диапазона.")
    page=lines[start-1:start-1+70]
    meta={"path":requested,"line":start,"end":start+len(page)-1}
    if mode=="D":
        outgoing=links_from(p,"\n".join(page))
        grant(db,args.run,outgoing)
        meta["links"]=outgoing
    log(db,args.run,"open",meta)
    return {**meta,"last_line":len(lines),"text":"\n".join(f"{n}: {s}" for n,s in enumerate(page,start))}

def records():
    return json.loads((ROOT/"catalog/metadata.json").read_text(encoding="utf-8"))

def filters(args):
    chosen={k:getattr(args,k) for k in ("category","tag","since","until") if getattr(args,k)}
    for k in ("since","until"):
        if k in chosen: date.fromisoformat(chosen[k])
    if chosen.get("since","")>chosen.get("until","9999"): raise ValueError("Проверьте порядок дат.")
    return chosen

def candidates(chosen):
    matches=[]
    for r in records():
        d=r["date"] or ""
        if chosen.get("category") and r["category"]!=chosen["category"]: continue
        if chosen.get("tag") and not set(chosen["tag"])<=set(r["tags"]): continue
        if any(k in chosen for k in ("since","until")) and not d: continue
        if d<chosen.get("since","") or d>chosen.get("until","9999"): continue
        matches.append(r)
    return matches

def search(db,args,mode):
    f=filters(args)
    if mode=="D": raise ValueError("В D поиск идёт по ссылкам от ROOT.md.")
    if mode!="C" and f: raise ValueError("Фильтры доступны только в C.")
    if not args.query.strip() and not f: raise ValueError("Нужен запрос или фильтр.")
    rows=json.loads((INDEX/"sections.json").read_text(encoding="utf-8"))
    selected={r["path"]:r for r in candidates(f)} if mode=="C" else None
    ranking=lexical(rows,args.query,selected)
    if mode=="B": ranking=hybrid(rows,args.query,ranking)
    if mode=="C" and not args.query.strip():
        ranking=[i for i,r in enumerate(rows) if r["path"] in selected]
    seen=set()
    hits=[]
    for i in ranking:
        row=rows[i]
        path=row["path"]
        if path in seen: continue
        seen.add(path)
        data={k:row[k] for k in ("path","section","start","end")}
        data["excerpt"]=row["text"][:440]
        if mode=="C":
            data.update({k:selected[path][k] for k in ("category","date","tags")})
        hits.append(data)
        if len(hits)>=args.limit: break
    grant(db,args.run,seen)
    engine={"A":"BM25","B":"E5+BM25/RRF","C":"BM25+metadata"}[mode]
    log(db,args.run,"search",{"engine":engine,"query":args.query,"filters":f,"paths":[h["path"] for h in hits]})
    return {"mode":mode,"engine":engine,"results":hits}

def main(argv):
    if len(argv)==2 and argv[0]=="begin" and argv[1] in "ABCD" and len(argv[1])==1:
        with trace_db() as db:
            run=secrets.token_hex(5)
            db.execute("INSERT INTO runs VALUES(?,?)",(run,argv[1]))
            log(db,run,"begin",{"mode":argv[1]})
            if argv[1]=="D": grant(db,run,[ROOT_MAP])
        public({"run":run,"mode":argv[1],**({"root":ROOT_MAP} if argv[1]=="D" else {})})
        return 0
    parser=argparse.ArgumentParser(description="Начало: python3 find.py begin A")
    parser.add_argument("run")
    sub=parser.add_subparsers(dest="op",required=True)
    q=sub.add_parser("search")
    q.add_argument("query",nargs="?",default="")
    q.add_argument("--limit",type=int,choices=range(1,21),default=6)
    for k in ("category","since","until"): q.add_argument("--"+k)
    q.add_argument("--tag",action="append")
    o=sub.add_parser("open")
    o.add_argument("path")
    o.add_argument("--line",type=int,default=1)
    sub.add_parser("facets")
    args=parser.parse_args(argv)
    with trace_db() as db:
        row=db.execute("SELECT mode FROM runs WHERE id=?",(args.run,)).fetchone()
        if not row:
            print("Неизвестный прогон.",file=sys.stderr)
            return 2
        mode=row[0]
        if args.op=="search" and mode=="B": ensure_vector_runtime()
        try:
            if args.op=="open": result=read_one(db,args,mode)
            elif args.op=="search": result=search(db,args,mode)
            elif mode=="C":
                data=records()
                result={"categories":sorted({r["category"] for r in data}),
                        "tags":sorted({t for r in data for t in r["tags"]})}
                log(db,args.run,"facets",{})
            else: raise ValueError("Справочник фильтров доступен только в C.")
        except ValueError as e:
            log(db,args.run,"denied",{"operation":args.op,"reason":str(e)})
            print(str(e),file=sys.stderr)
            return 2
    public(result)
    return 0

if __name__=="__main__": raise SystemExit(main(sys.argv[1:]))
