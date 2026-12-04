"""Integration checks of the learner's entry point in a fresh copy."""
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile

def verify(src,temp):
    pg=temp/"playground"
    pg.mkdir()
    copies=("files","wiki","catalog","searchkit","find.py","AGENTS.md",".clinerules",".clineignore")
    for item in copies:
        p=src/item
        if p.is_dir():
            shutil.copytree(p,pg/item,ignore=shutil.ignore_patterns("__pycache__"))
        else: shutil.copyfile(p,pg/item)
    def call(*args,ok=True):
        cmd=subprocess.run([sys.executable,"find.py",*args],cwd=pg,capture_output=True,text=True,encoding="utf-8")
        if ok:
            assert cmd.returncode==0,(args,cmd.stderr)
            return json.loads(cmd.stdout)
        assert cmd.returncode!=0,("Unexpected permission",args)
    expected={"A":"BM25","B":"E5+BM25/RRF","C":"BM25+metadata"}
    gold="files/П-17-Лист-регистрации-51.md"
    for mode in "ABCD":
        run=call("begin",mode)["run"]
        call(run,"open",gold,ok=False)
        call(run,"open","../ведущему/План-практики.md",ok=False)
        if mode in "ABC":
            call(run,"open","catalog/map/ROOT.md",ok=False)
            result=call(run,"search","К-51/6 комплект 09:32")
            assert result["engine"]==expected[mode]
            assert gold in {r["path"] for r in result["results"]}
            assert "09:32" in call(run,"open",gold)["text"]
        if mode in "AB":
            call(run,"facets",ok=False)
            call(run,"search","запись","--until","2026-11-20",ok=False)
        if mode=="C":
            facets=call(run,"facets")
            assert facets["categories"] and facets["tags"]
            rows=call(run,"search","","--since","2026-11-24","--until","2026-11-27","--limit","20")["results"]
            assert rows and all("2026-11-24"<=r["date"]<="2026-11-27" for r in rows)
            assert not call(run,"search","","--tag","несуществующий рабочий тег")["results"]
        if mode=="D":
            call(run,"search","школа",ok=False)
            call(run,"facets",ok=False)
            root=call(run,"open","catalog/map/ROOT.md")
            next_node=next(t for t in root["links"] if t.startswith("catalog/map/"))
            assert "text" in call(run,"open",next_node)
        db=sqlite3.connect(pg/"work/.runs.sqlite3")
        rows=db.execute("SELECT op,data FROM actions WHERE run=? ORDER BY id",(run,)).fetchall()
        assert rows[0][0]=="begin" and any(op=="denied" for op,_ in rows)
        db.close()
        print(f"{mode}: проверки разрешённых и запрещённых инструментов пройдены, событий {len(rows)}.")
    assert not list((pg/"work").glob("*.md"))

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as temp:
        verify(Path(__file__).resolve().parents[1]/"playground",Path(temp))
