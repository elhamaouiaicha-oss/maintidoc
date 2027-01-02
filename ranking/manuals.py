"""Index local de pages de référence. Les PDF ne sont pas redistribués."""
import json
import hashlib
import sys
import httpx
import pymupdf
from maintidoc.config import settings

SOURCES = [
    ("DOE-OM-3.pdf","électricité", [59,80],
     "https://www.energy.gov/sites/default/files/2020/04/f74/omguide_complete_w-eo-disclaimer.pdf",
     "9cf0adbc462c73b7ec20f97b21643ba709c2c7c4571ff6630a2d628d78e3147c"),
    ("MSHA-BP-49.pdf","convoyeur",[1],
     "https://arlweb.msha.gov/S%26HINFO/bpcards/conveyor/BP-49.pdf",
     "40a5e88f38aafe67f76d33ece5cba4b44be46ec6ce9a892b5eab02475a623ed5")
]


def load():
    folder = settings.data_dir/"secure"/"manuals"
    folder.mkdir(exist_ok=True,parents=True)
    for filename,family,pages,url,sha in SOURCES:
        path = folder/filename
        raw = path.read_bytes() if path.exists() else httpx.get(
            url,timeout=60,follow_redirects=True).raise_for_status().content
        if hashlib.sha256(raw).hexdigest()!=sha:
            raise ValueError("Édition différente, contrôler la source avant import")
        if not path.exists():
            path.write_bytes(raw)
        meta = dict(group="atelier",family=family,version=sha[:12],url=url,
                    filename=filename,sha256=sha,reference_only=True,pages=pages)
        with pymupdf.open(path) as pdf:
            rows = [dict(kind="text",page=n,metadata=meta,
                         content=" ".join(pdf[n-1].get_text().split())) for n in pages]
            if any(len(r["content"])<80 for r in rows):
                raise ValueError(filename)
            print(filename,pages)
            yield "ref-"+sha[:16],meta,len(pdf),rows


def index():
    from maintidoc import access, db, models, qindex
    if "admin" not in access.roles():
        raise PermissionError
    with db.connect() as conn:
        for key,meta,total,rows in load():
            found = conn.execute("SELECT metadata FROM documents WHERE doc_id=%s",(key,)).fetchone()
            if found:
                if found["metadata"]!=meta:
                    raise ValueError("Conflit de version")
            else:
                vectors = models.embed_texts([r["content"] for r in rows],batch_size=1)
                with conn.transaction():
                    conn.execute("INSERT INTO documents(doc_id,filename,n_pages,metadata) VALUES (%s,%s,%s,%s::jsonb)",
                                 (key,meta["filename"],total,json.dumps(meta)))
                    db.insert_chunks(conn,key,[dict(r,embedding=v) for r,v in zip(rows,vectors,strict=True)])
            if qindex.sync(conn,key)!=len(rows):
                raise ValueError("Index incomplet")


if __name__=="__main__":
    if "--index" in sys.argv:
        index()
    else:
        list(load())
