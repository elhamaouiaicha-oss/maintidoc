"""Import texte des volumes FIST. Les PDF restent privés sur le poste."""
from pathlib import Path
import hashlib
import json
import re
import time

import pymupdf
import requests
from psycopg.types.json import Jsonb
from sklearn.feature_extraction.text import TfidfVectorizer

from maintidoc import access, db, models, qindex
from maintidoc.config import settings
from maintidoc.register import manual_record

CATALOG = Path(__file__).with_name("fist.json")


def catalog():
    entries = json.loads(CATALOG.read_text(encoding="utf8"))
    for field in ("volume","sha256","url"):
        if len({e[field] for e in entries})!=len(entries):
            raise ValueError("Doublon "+field)
    return entries


def source(e):
    digest = e["sha256"]
    if not re.fullmatch("[a-f0-9]{64}",digest) or not e["url"].startswith("https://www.usbr.gov/power/data/fist/"):
        raise ValueError("Source invalide")
    folder = settings.data_dir/"secure"/"fist"
    folder.mkdir(exist_ok=True,parents=True)
    path = folder/(digest+".pdf")
    if path.exists():
        raw = path.read_bytes()
    else:
        response = requests.get(e["url"],timeout=90)
        response.raise_for_status()
        raw = response.content
    if hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError("Édition différente : vérifier le catalogue")
    if not path.exists():
        path.write_bytes(raw)
    return path


def extract(e):
    with pymupdf.open(source(e)) as doc:
        if len(doc)!=e["pages"]:
            raise ValueError("Pagination différente")
        pages = [(p.number+1," ".join(p.get_text(sort=True).replace("\x00"," ").split())) for p in doc]
    return [(n,t) for n,t in pages if len(t)>=40 and not re.search(
        r"copyright|all rights reserved|reprinted (?:by|with) permission|courtesy of",t,re.I)]


def descriptors(title,pages):
    # Représentation courte par page, texte complet conservé pour la consultation.
    tf = TfidfVectorizer(stop_words="english",sublinear_tf=True,token_pattern=r"(?u)\b[a-z]{4,}\b")
    matrix = tf.fit_transform([t for _,t in pages])
    vocab = tf.get_feature_names_out()
    for row in matrix:
        terms = vocab[row.indices[row.data.argsort()[::-1][:14]]]
        yield title.split(",")[0][:72]+" : "+" ".join(terms)


def import_one(conn,e):
    code = e["volume"]
    key = "fist-"+e["sha256"]
    filename = "FIST "+code+" - "+e["title"].split(",")[0]+".pdf"
    version = e["title"][-4:]+"-"+e["sha256"][:8]
    meta = dict(group="atelier",family=e["family"],version=version,collection="FIST",
                volume=code,sha256=e["sha256"],url=e["url"],edition=e["title"],filename=filename,
                **manual_record("US Bureau of Reclamation · "+e["url"],e["family"],version,True))
    pages = extract(e)
    if not pages:
        raise ValueError(code)
    existing = conn.execute("SELECT metadata FROM documents WHERE doc_id=%s",(key,)).fetchone()
    if existing:
        if existing["metadata"]!=meta:
            raise ValueError("Conflit "+code)
    else:
        vectors = models.embed_texts(list(descriptors(e["title"],pages)),batch_size=8)
        rows = [dict(page=n,content=t,kind="text",metadata=meta,embedding=v)
                for (n,t),v in zip(pages,vectors,strict=True)]
        with conn.transaction():
            conn.execute("INSERT INTO documents(doc_id,filename,n_pages,metadata) VALUES (%s,%s,%s,%s)",
                         (key,filename,e["pages"],Jsonb(meta)))
            db.insert_chunks(conn,key,rows)
    if qindex.sync(conn,key)!=len(pages):
        raise ValueError("Index incomplet "+code)
    return len(pages)


def main():
    if "admin" not in access.roles():
        raise PermissionError
    start = time.monotonic()
    with db.connect() as conn:
        for e in sorted(catalog(),key=lambda e:e["pages"]):
            count = import_one(conn,e)
            print(e["volume"],count,round(time.monotonic()-start),flush=True)


if __name__=="__main__":
    main()
