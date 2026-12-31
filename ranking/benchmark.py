"""Mesure locale de 120 recherches et de 30 refus documentaires, sans LLM."""
import json
import time
from statistics import median
from .corpus import BASE
from maintidoc import qindex, db, models, access


def main():
    qs = [json.loads(line) for line in (BASE/"pairs.jsonl").read_text(encoding="utf8").splitlines()]
    start = time.perf_counter()
    vectors = models.embed_texts([r["query"] for r in qs], batch_size=4)
    embedding_seconds = time.perf_counter()-start
    report = []
    with db.connect() as conn:
        docs = [d for d in db.list_documents(conn) if d["metadata"].get("synthetic")]
        assert len(docs)==30
        for row, v in zip(qs,vectors,strict=True):
            tick = time.perf_counter()
            hits = qindex.search(conn,v,5,None,["text"])
            rank = next((i for i,h in enumerate(hits,1)
                         if h["metadata"]["filename"]==row["expected"]+".pdf"),None)
            report.append(dict(query=row["query"],expected=row["expected"],split=row["split"],
                               rank=rank,ms=round(1000*(time.perf_counter()-tick),1)))
        marker = access.actor.set("lecteur")
        try:
            for doc in docs:
                key = doc["doc_id"]
                denied = not (db.get_page_chunks(conn,key,1) or
                              qindex.search(conn,vectors[0],3,key,["text"]) or
                              db.search_chunks(conn,vectors[0],doc_id=key))
                report.append(dict(acl=doc["filename"], denied=denied))
        finally:
            access.actor.reset(marker)
    summary = dict(total=len(report), retrieval=len(qs),
                   top5=sum(bool(r.get("rank")) for r in report),
                   denied=sum(bool(r.get("denied")) for r in report),
                   median_query_ms=median(r["ms"] for r in report if "ms" in r),
                   encoding_s=round(embedding_seconds,1))
    (BASE/"benchmark.json").write_text(json.dumps({"summary":summary,"cases":report},
                                        indent=2,ensure_ascii=False),encoding="utf8")
    print(summary)
    assert summary["denied"]==30


if __name__=="__main__":
    main()
