"""Apprentissage supervisé sur paires et comparaison à candidats constants."""
import json
import math
import random
from .corpus import BASE, corpus
from maintidoc.ranking import INITIAL, MODEL, dot, features, metrics


def prepare():
    from maintidoc.models import embed_texts
    rows = list(corpus())
    queries = []
    for i, row in enumerate(rows):
        for q in [f"Sur le {row['family']}, quel suivi pour {row['topic']} ?",
                  f"Quelle observation pour le repère {row['code']} ?",
                  f"Which record describes the {row['en']} on this {('panel' if i<15 else 'conveyor')}?",
                  f"Je cherche la fiche {row['code']} concernant {row['topic']}"]:
            queries.append((i,q))
    vec = embed_texts([r["text"] for r in rows]+[q for _,q in queries], batch_size=4)
    samples = []
    for (target,q),v in zip(queries,vec[len(rows):], strict=True):
        # Les fiches de validation sont exclues de toute paire d’apprentissage.
        test = target%5 == 4
        scores = [(dot(v,vec[i]),i) for i in range(len(rows)) if test or i%5 != 4]
        top = sorted(scores,reverse=True)[:10]
        if not test and target not in [i for _,i in top]:
            top[-1] = (dot(v,vec[target]),target)
        samples.append({"split":"val" if test else "train", "query":q,
                        "expected":rows[target]["code"], "source":"synthetic",
                        "candidates":[{"code":rows[i]["code"],"text":rows[i]["text"],
                        "score":s,"label":int(i == target)} for s,i in top]})
    (BASE/"pairs.jsonl").write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in samples),encoding="utf8")


def train(path, output=MODEL):
    samples = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
    groups = {"train":[], "val":[]}
    for row in samples:
        entries = [(features(row["query"],r["text"],r["score"]),r["label"]) for r in row["candidates"]]
        if any(label not in (0,1) for _,label in entries):
            raise ValueError("Étiquette invalide")
        groups[row["split"]].append(entries)
    train_rows = [pair for group in groups["train"] for pair in group]
    if not train_rows:
        raise ValueError("Aucune paire")
    rng = random.Random(42)
    w = INITIAL.copy()
    for epoch in range(40):
        rng.shuffle(train_rows)
        for x,y in train_rows:
            error = (y - 1/(1+math.exp(-dot(w,x)))) * (5 if y else 1)
            w = [a+0.04*(error*b-0.001*a) for a,b in zip(w,x)]
    results = {}
    for name, coeff in [("base",None),("initial",INITIAL),("adapted",w)]:
        ranked = []
        for group in groups["val"]:
            order = sorted(group,key=lambda p:dot(coeff,p[0]) if coeff else p[0][0],reverse=True)
            ranked.append([label for _,label in order])
        results[name] = metrics(ranked)
    report = dict(version=1, weights=w, provenance=sorted({r["source"] for r in samples}),
                  training_pairs=len(train_rows), validation_queries=len(groups["val"]), scores=results)
    output.write_text(json.dumps(report,indent=2),encoding="utf8")
    print(report)


if __name__ == "__main__":
    import sys
    if "--prepare" in sys.argv:
        prepare()
    if "--reviewed" in sys.argv:
        from maintidoc import review
        rows = [json.loads(line) for line in review.SOURCE.read_text(encoding="utf8").splitlines()]
        records = review.decisions()
        reviewed = list(review.export(rows, records))
        if len(reviewed) != len(rows):
            raise SystemExit(f"Relecture incomplète ({len(reviewed)}/{len(rows)} questions). Aucun modèle écrit.")
        for split in ("train", "val"):
            labels = {c["label"] for line in reviewed for r in [json.loads(line)]
                      if r["split"] == split for c in r["candidates"]}
            if labels != {0,1}:
                raise SystemExit("Chaque jeu doit contenir des exemples positifs et négatifs.")
        folder = review.settings.data_dir / "secure"
        pairs = folder / "reviewed.jsonl"
        pairs.write_text("".join(reviewed), encoding="utf8")
        train(pairs,folder / "reviewed-model.json")
    else:
        from .audit import check
        check([json.loads(line) for line in (BASE/"pairs.jsonl").read_bytes().splitlines()])
        train(BASE/"pairs.jsonl")
