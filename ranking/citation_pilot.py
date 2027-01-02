"""Génération locale sur pages imposées, sans évaluer le moteur de recherche."""
import json
import re
import time
import ollama
import pymupdf
from .corpus import BASE
from maintidoc import db, workflow
from maintidoc.config import settings
from maintidoc.rag_pipeline import RagAnswer, SYSTEM_PROMPT, format_context
from maintidoc.retrieval import _chunk_to_hit


def main():
    model = "llama3.2:3b"
    client = ollama.Client(host=settings.ollama_host,timeout=180)
    cases = []
    with db.connect() as conn:
        for code in ("PAN-05","CV-20"):
            name = code+".pdf"
            row = conn.execute("""SELECT c.*, 1.0 AS score FROM chunks c JOIN documents d
                ON d.doc_id=c.doc_id WHERE d.metadata->>'synthetic'='true'
                AND c.metadata->>'filename'=%s AND c.page=1 AND c.kind='text'""",(name,)).fetchone()
            hits = [_chunk_to_hit(row)]
            with pymupdf.open(BASE/"demo"/name) as pdf:
                text = " ".join(pdf[0].get_text().split())
                expected = re.search(r"DEMO-\d+",text).group()
            prompt = format_context(hits)+f"\nQuelle est la référence de suivi de {code} ? Réponds uniquement par la référence et sa citation."
            start = time.perf_counter()
            response = client.chat(model=model,keep_alive=0 if code=="CV-20" else "2m",
                messages=[{"role":"system","content":workflow.POLICY+SYSTEM_PROMPT},
                          {"role":"user","content":prompt}],
                options={"temperature":0,"num_thread":3,"num_ctx":1024,"num_predict":40})
            output = response["message"]["content"]
            answer = workflow.verify({"result":RagAnswer(output,hits)})["answer"]
            supported = (re.findall(r"DEMO-\d+",answer.text)==[expected] and
                         any(c.document==name and c.page==1 and expected in c.extrait
                             and " ".join(c.extrait.split()) in text for c in answer.citations))
            cases.append(dict(pdf=name,page=1,expected=expected,output=output,verified=supported,
                              seconds=round(time.perf_counter()-start,2)))
    print(cases)
    (BASE/"citations.json").write_text(json.dumps(dict(model=model,cases=cases),
                                                 indent=2,ensure_ascii=False),encoding="utf8")


if __name__=="__main__":
    main()
