"""Contrôle des annotations synthétiques, indépendant des avis humains."""
import hashlib
import json
import re
import pymupdf
from .corpus import BASE


def check(rows):
    docs = json.loads((BASE/"corpus.json").read_text(encoding="utf8"))
    texts = {d["code"]:d["text"] for d in docs}
    fingerprints = {}
    for code, text in texts.items():
        path = BASE/"demo"/(code+".pdf")
        with pymupdf.open(path) as pdf:
            if text not in " ".join(pdf[0].get_text().split()):
                raise ValueError(code)
        fingerprints[code] = hashlib.sha256(path.read_bytes()).hexdigest()
    seen, train, validation = set(), set(), set()
    counts = {"train":0, "val":0}
    positives = 0
    for row in rows:
        q = row["query"]
        codes = re.findall(r"\b(?:PAN|CV)-\d+\b",q)
        if not codes:
            codes = [d["code"] for d in docs if q.endswith("pour "+d["topic"]+" ?")
                     or ("describes the "+d["en"]+" on ") in q]
        if q in seen or codes != [row["expected"]] or codes[0] not in texts:
            raise ValueError(q)
        seen.add(q)
        group = row["candidates"]
        if len(group)!=10 or len({c["code"] for c in group})!=10:
            raise ValueError(q)
        if row["split"]=="val":
            validation.update(codes)
        else:
            train.update(c["code"] for c in group)
        for c in group:
            if (texts[c["code"]] != c["text"] or not -1.001 <= c["score"] <= 1.001
                    or c["label"] != int(c["code"]==codes[0])):
                raise ValueError((q,c["code"]))
            counts[row["split"]] += 1
            positives += c["label"]
    if train & validation or counts != {"train":960,"val":240} or len(validation)!=6:
        raise ValueError("Partition incohérente")
    return dict(mode="automatique, données fictives",pairs=counts,positives=positives,
                questions=len(seen),pdf_sha256=fingerprints)


if __name__=="__main__":
    src = (BASE/"pairs.jsonl").read_bytes()
    report = check([json.loads(line) for line in src.splitlines()])
    report["sha256"] = hashlib.sha256(src).hexdigest()
    (BASE/"audit.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print(report["pairs"])
