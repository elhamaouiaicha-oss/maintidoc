"""Mesure locale de 120 recherches et de 30 refus documentaires, sans LLM."""
import json
import time
from statistics import median
from .corpus import BASE
from maintidoc import qindex, db, models, access


def main():
    qs = [json.loads(line) for line in (BASE/"pairs.jsonl").read_text(encoding="utf8").splitlines()]
    import psutil
    import pymupdf
    process = psutil.Process()
    pages = {}
    for pdf in (BASE/"demo").glob("*.pdf"):
        with pymupdf.open(pdf) as source:
            pages[pdf.name] = " ".join(source[0].get_text().split())
    cpu = time.process_time()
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
            elapsed = time.perf_counter()-tick
            first = hits[0] if hits else None
            matched = False
            if rank == 1 and first["page"] == 1:
                page = pages[row["expected"]+".pdf"]
                excerpt = " ".join(first["content"].split())
                matched = bool(excerpt and (excerpt in page or page in excerpt))
            report.append(dict(top1_pdf_verified=matched,query=row["query"],expected=row["expected"],split=row["split"],
                               rank=rank,ms=round(1000*elapsed,1)))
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
    times = sorted(r["ms"] for r in report if "ms" in r)
    mem = process.memory_info()
    summary = dict(cpu_s=round(time.process_time()-cpu,2),
                   wall_s=round(time.perf_counter()-start,2),
                   peak_working_set_mib=round(mem.peak_wset/1048576) if hasattr(mem,"peak_wset") else None,
                   p95_query_ms=times[(95*len(times)+99)//100-1],
                   top1_pdf_verified=sum(bool(r.get("top1_pdf_verified")) for r in report),
                   validation_top5=sum(bool(r["rank"]) for r in report if r.get("split")=="val"),
                   total=len(report), retrieval=len(qs),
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
