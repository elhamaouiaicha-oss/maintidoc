"""Contrôle en lecture seule du corpus FIST sur le poste."""
from collections import Counter
import json
from .fist import catalog, extract, CATALOG
from maintidoc import db, qindex, access, register


def main():
    entries = catalog()
    report = []
    with db.connect() as conn:
        docs = [d for d in db.list_documents(conn) if d["metadata"].get("collection")=="FIST"]
        rows = register.inventory(docs)
        if len(rows)!=len(entries):
            raise ValueError(f"{len(rows)}/{len(entries)} volumes")
        for e in entries:
            key = "fist-"+e["sha256"]
            expected = dict(extract(e))
            pages = conn.execute("SELECT page,content,embedding FROM chunks WHERE doc_id=%s ORDER BY page",(key,)).fetchall()
            if not pages or len(pages)!=len(expected) or any(expected.get(r["page"])!=r["content"] for r in pages):
                raise ValueError("Pages incohérentes "+key)
            vector = pages[len(pages)//2]["embedding"].to_list()
            for user,allowed in [("technicien",True),("lecteur",False)]:
                token = access.actor.set(user)
                try:
                    results = [db.get_page_chunks(conn,key,pages[0]["page"]),
                               db.search_chunks(conn,vector,k=1,doc_id=key),
                               qindex.search(conn,vector,1,key,["text"])]
                    if any(bool(hits)!=allowed or any(h["doc_id"]!=key for h in hits) for hits in results):
                        raise ValueError("Contrôle des accès "+key)
                finally:
                    access.actor.reset(token)
            report.append(dict(volume=e["volume"],pages=len(pages),acl_ok=True))
    summary = dict(volumes=len(rows),families=dict(Counter(r["Famille"] for r in rows)),
                   pages_indexed=sum(r["pages"] for r in report),pages_pdf=sum(e["pages"] for e in entries))
    print(summary)
    CATALOG.with_name("fist-check.json").write_text(json.dumps(dict(summary=summary,results=report),
        ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
