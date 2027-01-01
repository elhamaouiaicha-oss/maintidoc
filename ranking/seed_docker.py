"""Copie locale des fiches synthétiques déjà vectorisées vers la pile de démonstration."""
import json
import subprocess
from maintidoc import db

IMPORT = """
import json, sys
from maintidoc import db, qindex
docs = json.load(sys.stdin)
with db.connect() as conn:
    with conn.transaction():
        for d in docs:
            if conn.execute('SELECT 1 FROM documents WHERE doc_id=%s',(d['doc_id'],)).fetchone():
                continue
            db.replace_document(conn,d['doc_id'],d['filename'],d['n_pages'],d['metadata'])
            db.insert_chunks(conn,d['doc_id'],d['rows'])
    print(qindex.sync(conn), 'passages synchronisés')
"""


def main():
    with db.connect() as conn:
        docs = [d for d in db.list_documents(conn) if d["filename"].startswith("DEMO - ")
                and d["metadata"].get("synthetic") is True and d["metadata"].get("group")=="atelier"]
        if len(docs)!=30:
            raise ValueError("Les 30 fiches de démonstration doivent être indexées localement")
        for d in docs:
            d["rows"] = conn.execute("SELECT kind,page,content,metadata,embedding FROM chunks WHERE doc_id=%s",
                                     (d["doc_id"],)).fetchall()
            for row in d["rows"]:
                if not row["metadata"].get("synthetic"):
                    raise ValueError("Passage non synthétique")
                row["embedding"]=row["embedding"].to_list()
    subprocess.run(["docker","compose","--env-file",".local/compose.env","-f","compose.stack.yml",
                    "exec","-T","api","python","-c",IMPORT],
                   input=json.dumps(docs,default=str).encode(),check=True)


if __name__ == "__main__":
    main()
