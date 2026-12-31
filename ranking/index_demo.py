"""Indexation volontaire des fiches fictives dans le groupe atelier."""
from .corpus import BASE, corpus
from maintidoc import db, models, access
from maintidoc.extraction import extract_pdf
from maintidoc.ingestion import build_chunk_rows


def index():
    if "admin" not in access.roles():
        raise PermissionError
    db.init_db()
    batches = []
    for row in corpus():
        parsed = extract_pdf(BASE / "demo" / (row["code"] + ".pdf"))
        chunks = build_chunk_rows(parsed)
        if not chunks or row["code"] not in chunks[0]["content"]:
            raise ValueError(row["code"])
        batches.append((parsed, chunks, row["family"]))
    all_rows = [r for _,rows,_ in batches for r in rows]
    vectors = models.embed_texts([r["content"] for r in all_rows], batch_size=4)
    for row,vec in zip(all_rows,vectors,strict=True):
        row.update(embedding=vec)
        row["metadata"].update(version="1", synthetic=True)
    with db.connect() as conn, conn.transaction():
        for doc,rows,family in batches:
            previous = conn.execute("SELECT metadata FROM documents WHERE doc_id=%s",(doc.doc_id,)).fetchone()
            if previous and not previous["metadata"].get("synthetic"):
                raise ValueError("Collision de document")
            db.replace_document(conn, doc.doc_id, "DEMO - " + doc.filename, doc.n_pages,
                                {"group":"atelier","family":family,"version":"1","synthetic":True})
            db.insert_chunks(conn, doc.doc_id,rows)
    print(len(batches),"fiches fictives indexées")


if __name__ == "__main__":
    index()
