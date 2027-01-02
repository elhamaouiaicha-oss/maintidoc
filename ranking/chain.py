"""Recherche sans PDF imposé, puis génération et vérification sur six fiches réservées."""
import json
import re
import time
import ollama
import pymupdf
from .corpus import BASE
from maintidoc import retrieval, workflow
from maintidoc.config import settings
from maintidoc.rag_pipeline import RagAnswer, SYSTEM_PROMPT, format_context


def supported(answer,name,page):
    expected = re.search(r"DEMO-\d+",page).group()
    return (re.findall(r"DEMO-\d+",answer.text)==[expected]
            and len(answer.citations)==1
            and all(c.document==name and c.page==1 and expected in c.extrait
                    and " ".join(c.extrait.split()) in page for c in answer.citations))


def main():
    model = "llama3.2:3b"
    client = ollama.Client(host=settings.ollama_host,timeout=240)
    rows = [json.loads(line) for line in (BASE/"pairs.jsonl").read_bytes().splitlines()]
    codes = sorted({r["expected"] for r in rows if r["split"]=="val"})
    results = []
    for code in codes:
        name = code+".pdf"
        with pymupdf.open(BASE/"demo"/name) as pdf:
            page = " ".join(pdf[0].get_text().split())
        query = f"Quelle est la référence de suivi de {code} ?"
        start = time.monotonic()
        hits = retrieval.search_passages(query,k=3)
        # Ne transmettre au modèle que les fiches pédagogiques du jeu.
        hits = [h for h in hits if h.metadata.get("synthetic")]
        prompt = format_context(hits)+"\nQuestion : "+query+" Recopie seulement le code DEMO et une citation [S1], [S2] ou [S3] correspondant à la fiche."
        response = client.chat(model=model,keep_alive=0 if code==codes[-1] else "3m",
            messages=[{"role":"system","content":workflow.POLICY+SYSTEM_PROMPT},
                      {"role":"user","content":prompt}],
            options={"temperature":0,"num_thread":3,"num_ctx":2048,"num_predict":32})
        raw = response["message"]["content"]
        answer = workflow.verify({"result":RagAnswer(raw,hits)})["answer"]
        case = dict(code=code,rank=next((i for i,h in enumerate(hits,1) if h.metadata["filename"]==name),None),
                    verified=supported(answer,name,page),seconds=round(time.monotonic()-start,2))
        results.append(case)
        print(case,flush=True)
    (BASE/"chain.json").write_text(json.dumps(dict(model=model,cases=results),indent=2),encoding="utf8")


if __name__=="__main__":
    main()
