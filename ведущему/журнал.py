"""Read the actual retrieval events for one run."""
import json
from pathlib import Path
import sqlite3
import sys

if __name__=="__main__":
    if len(sys.argv)!=2: raise SystemExit("python3 журнал.py RUN")
    path=Path(__file__).resolve().parents[1]/"playground/work/.runs.sqlite3"
    db=sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)
    rows=db.execute("SELECT stamp,op,data FROM actions WHERE run=? ORDER BY id",(sys.argv[1],)).fetchall()
    if not rows: raise SystemExit("Прогон не найден.")
    for stamp,op,data in rows:
        print(stamp,op,json.dumps(json.loads(data),ensure_ascii=False))
