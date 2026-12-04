"""Instructor operation: run once after editing sources and before rehearsal."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from engine import Encoder,INDEX,digest,ensure_vector_runtime,sections,source_paths

def main():
    ensure_vector_runtime()
    import numpy as np
    paths=source_paths()
    rows=[row for p in paths for row in sections(p)]
    def text_for(row):
        return "passage: "+row["title"]+" — "+row["section"]+"\n"+row["text"]
    texts=[text_for(row) for row in rows]
    cached={}
    if (INDEX/"sections.json").exists() and (INDEX/"vectors.npy").exists():
        old=json.loads((INDEX/"sections.json").read_text(encoding="utf-8"))
        previous=np.load(INDEX/"vectors.npy",allow_pickle=False)
        if previous.shape==(len(old),384) and (INDEX/"digest.txt").read_text(encoding="utf-8")==digest(old):
            cached=dict(zip((text_for(row) for row in old),previous))
    missing=list(dict.fromkeys(text for text in texts if text not in cached))
    if missing:
        encoder=Encoder()
        for start in range(0,len(missing),12):
            batch=missing[start:start+12]
            cached.update(zip(batch,encoder.encode(batch)))
    vectors=[cached[text] for text in texts]
    INDEX.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=INDEX) as temp:
        dest=Path(temp)
        np.save(dest/"vectors.npy",np.vstack(vectors))
        (dest/"sections.json").write_text(json.dumps(rows,ensure_ascii=False),encoding="utf-8")
        (dest/"digest.txt").write_text(digest(rows))
        for name in ("sections.json","vectors.npy","digest.txt"):
            (dest/name).replace(INDEX/name)
    print(f"{len(paths)} документов, {len(rows)} фрагментов, 384 координаты.")

if __name__=="__main__": main()
