"""Miroir des passages PGVector. Les autorisations sont relues dans PostgreSQL."""
import os
from functools import lru_cache

from . import db
from .config import settings


@lru_cache(maxsize=1)
def client():
    from qdrant_client import QdrantClient
    return QdrantClient(url=os.environ["QDRANT_URL"], timeout=10, check_compatibility=False)


def sync(conn, doc_id=None):
    from qdrant_client import models as q
    c = client()
    if not c.collection_exists("passages"):
        c.create_collection("passages", vectors_config=q.VectorParams(
            size=settings.text_embed_dim, distance=q.Distance.COSINE))
    rows = conn.execute("""
        SELECT c.id,c.doc_id,c.kind,c.page,c.embedding,d.metadata,d.filename
        FROM chunks c JOIN documents d USING(doc_id)
        WHERE (%s::text IS NULL OR c.doc_id = %s)""", (doc_id, doc_id)).fetchall()
    for start in range(0, len(rows), 64):
        points = [q.PointStruct(id=r["id"], vector=r["embedding"].tolist(),
                  payload={k: v for k, v in r.items() if k != "embedding"})
                  for r in rows[start:start + 64]]
        c.upsert("passages", points=points, wait=True)
    return len(rows)


def search(conn, vector, k, doc_id, kinds):
    from qdrant_client import models as q
    docs = [d["doc_id"] for d in db.list_documents(conn) if not doc_id or d["doc_id"] == doc_id]
    if not docs:
        return []
    filters = [q.FieldCondition(key=key, match=q.MatchAny(any=values))
               for key, values in [("doc_id", docs), ("kind", list(kinds))]]
    hits = client().query_points("passages", query=vector, query_filter=q.Filter(must=filters),
                                 limit=k, with_payload=False).points
    scores = {int(h.id): h.score for h in hits}
    rows = conn.execute("SELECT id,doc_id,kind,page,content,metadata FROM chunks "
                        "WHERE id=ANY(%s) AND doc_id=ANY(%s) AND kind=ANY(%s)",
                        (list(scores), docs, list(kinds))).fetchall()
    return sorted([dict(r, score=scores[r["id"]]) for r in rows], key=lambda r: -r["score"])


if __name__ == "__main__":
    with db.connect() as conn:
        print(sync(conn), "passages synchronisés")
