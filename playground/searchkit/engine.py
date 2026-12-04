"""Corpus indexing and ranking. No network calls."""
import gzip
import hashlib
import json
import math
import os
from collections import Counter
from pathlib import Path
import re
import sys
import shutil
import subprocess

KIT = Path(__file__).resolve().parent
ROOT = KIT.parent
INDEX = KIT / "index"
MODEL = KIT / "model"

def runtime_python():
    if os.environ.get("VALUECHAIN_PYTHON"):
        return Path(os.environ["VALUECHAIN_PYTHON"])
    if sys.platform == "darwin":
        cache = Path.home() / "Library/Caches"
    else:
        cache = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return cache / "ValueChainSearch/runtime" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

def ensure_vector_runtime():
    try:
        import numpy, onnxruntime, tokenizers
    except ImportError:
        py = runtime_python()
        if not py.is_file():
            if sys.version_info[:2] == (3, 11):
                installer = [sys.executable]
            elif shutil.which("python3.11"):
                installer = [shutil.which("python3.11")]
            elif os.name == "nt" and shutil.which("py"):
                installer = [shutil.which("py"), "-3.11"]
            else:
                raise SystemExit("Для первого запуска режима B нужен Python 3.11. Установите его и повторите запрос.")
            subprocess.run([*installer, str(KIT/"setup_runtime.py")], check=True, stdout=sys.stderr)
        if py.is_file() and Path(sys.executable) != py:
            result = subprocess.run([str(py), *sys.argv], check=False)
            raise SystemExit(result.returncode)
        raise SystemExit("Для режима B ведущему нужно выполнить инструкцию по установке Python-среды.")

STOP = set("и в во из от на у по с со к для до при или как что это за о об ли а бы из их какие какой какая когда он они нужно можно после".split())

def words(text):
    return [w for w in re.findall(r"[a-zа-я0-9]+", text.lower().replace("ё","е")) if w not in STOP]

def source_paths():
    return sorted(p for group in ("files", "wiki") for p in (ROOT/group).rglob("*.md"))

def sections(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    title = lines[0].lstrip("# ")
    heading = title
    block = []
    carry = ""
    header = ""
    def emit():
        if block:
            data = "\n".join(s for _,s in block).strip()
            if data:
                yield {"path":path.relative_to(ROOT).as_posix(), "title":title, "section":heading,
                       "start":block[0][0], "end":block[-1][0], "text":(carry+data).strip()}
    size = 0
    for n,line in enumerate(lines[1:],2):
        if re.match(r"^#{1,6}\s",line):
            yield from emit()
            heading = line.lstrip("# ")
            block = []
            size = 0
            carry = header = ""
        else:
            is_table = line.lstrip().startswith("|")
            if size > 820 and line.strip():
                yield from emit()
                block = []
                size = 0
                # Preserve column names for rows continuing a table in a new fragment.
                carry = (header+"\n") if is_table and header else ""
            if is_table and not header:
                header = line
            if not is_table:
                header = ""
            if line.strip() or block:
                block.append((n,line))
                size += len(line)
    yield from emit()

def digest(rows):
    return hashlib.sha256(json.dumps(rows,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def lexical(rows, query, allowed):
    terms = set(words(query))
    if not terms:
        return []
    # Corpus-wide inverse document frequency. Filters narrow candidates, not IDF.
    counts = [Counter(words(r["title"]+" "+r["section"]+" "+r["text"])) for r in rows]
    sizes = [sum(c.values()) for c in counts]
    avg = max(1,sum(sizes)/max(1,len(rows)))
    freq = Counter(w for c in counts for w in terms.intersection(c))
    hits=[]
    for i,c in enumerate(counts):
        if allowed is not None and rows[i]["path"] not in allowed: continue
        score=0
        for w in terms.intersection(c):
            idf=math.log1p((len(rows)-freq[w]+0.5)/(freq[w]+0.5))
            score += idf*c[w]*2.2/(c[w]+1.2*(0.25+0.75*sizes[i]/avg))
        if score: hits.append((score,i))
    return [i for _,i in sorted(hits,key=lambda pair:(-pair[0],pair[1]))]

class Encoder:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        ort.disable_telemetry_events()
        self.tokenizer=Tokenizer.from_file(str(MODEL/"tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=384)
        self.tokenizer.enable_padding(pad_id=1,pad_token="<pad>")
        options=ort.SessionOptions()
        options.intra_op_num_threads=3
        options.inter_op_num_threads=1
        with gzip.open(MODEL/"e5.onnx.gz","rb") as model:
            self.session=ort.InferenceSession(model.read(),sess_options=options,providers=["CPUExecutionProvider"])

    def encode(self,texts):
        import numpy as np
        items=self.tokenizer.encode_batch(texts)
        feeds={"input_ids":np.array([a.ids for a in items],dtype=np.int64),
               "attention_mask":np.array([a.attention_mask for a in items],dtype=np.int64),
               "token_type_ids":np.array([a.type_ids for a in items],dtype=np.int64)}
        args={v.name:feeds[v.name] for v in self.session.get_inputs()}
        hidden=self.session.run(None,args)[0]
        mask=feeds["attention_mask"][:,:,None]
        pooled=(hidden*mask).sum(axis=1)/mask.sum(axis=1)
        return (pooled/np.maximum(np.linalg.norm(pooled,axis=1,keepdims=True),1e-12)).astype("float32")

def hybrid(rows,query,lex):
    import numpy as np
    vec=np.load(INDEX/"vectors.npy",allow_pickle=False)
    if vec.shape!=(len(rows),384) or (INDEX/"digest.txt").read_text(encoding="utf-8").strip()!=digest(rows):
        raise SystemExit("Несогласованные части индекса. Ведущему нужно перестроить индекс.")
    similarities=vec @ Encoder().encode(["query: "+query])[0]
    semantic=np.argsort(-similarities,kind="stable")
    scores=Counter()
    for ranking in (lex[:60],semantic[:60]):
        for n,i in enumerate(ranking,1): scores[int(i)]+=1/(45+n)
    return [i for i,_ in scores.most_common()]
