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
            registrations = call(run, "search", "", "--tag", "регистрация комплектов",
                                 "--since", "2026-11-24", "--until", "2026-11-27")["results"]
            assert {row["path"] for row in registrations} == {
                "files/Отметка-канцелярии_14758.md", "files/Регкарта_95856.md",
                "files/Журнал_выписка_56836.md", "files/Отметка-канцелярии_89613.md",
            }
        if mode=="D":
            call(run,"search","школа",ok=False)
            call(run,"facets",ok=False)
            root=call(run,"open","catalog/map/ROOT.md")
            branch = "catalog/map/reporting/фс-2-выписки-и-исправления"
            steps = ["catalog/map/reporting.md", branch + ".md",
                     branch + "/wiki--Учёт--Выписка-ноябрь.md", "wiki/Учёт/Выписка-ноябрь.md"]
            page = root
            for path in steps:
                assert path in page["links"]
                page = call(run, "open", path)
            assert "15:08" in page["text"]
        db=sqlite3.connect(pg/"work/.runs.sqlite3")
        rows=db.execute("SELECT op,data FROM actions WHERE run=? ORDER BY id",(run,)).fetchall()
        assert rows[0][0]=="begin" and any(op=="denied" for op,_ in rows)
        db.close()
        print(f"{mode}: проверки разрешённых и запрещённых инструментов пройдены, событий {len(rows)}.")
    assert not list((pg/"work").glob("*.md"))

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as temp:
        verify(Path(__file__).resolve().parents[1]/"playground",Path(temp))
