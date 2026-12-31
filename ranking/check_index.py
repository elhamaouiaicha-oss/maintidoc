"""Vérifie la parité des index et le filtrage avec une requête de référence."""
from maintidoc import qindex, db, access

with db.connect() as conn:
    row = conn.execute("SELECT c.doc_id, embedding FROM chunks c JOIN documents d USING(doc_id) "
                       "WHERE d.metadata->>'group'='atelier' AND kind='text' LIMIT 1").fetchone()
    vector = row["embedding"].to_list()
    for user in ["local", "technicien", "lecteur"]:
        access.actor.set(user)
        visible = db.list_documents(conn)
        expected = user != "lecteur"
        assert bool(db.get_page_chunks(conn, row["doc_id"], 1)) == expected
        for result in [db.search_chunks(conn, vector, doc_id=row["doc_id"]),
                       qindex.search(conn, vector, 3, row["doc_id"], ["text"])]:
            assert bool(result) == expected
        print(user, len(visible), "documents visibles, contrôle réussi")
