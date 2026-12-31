"""Reclassement léger de candidats sémantiques avec des indices FR/EN."""
import json
import math
import os
import re
import unicodedata
from functools import lru_cache
from .config import ROOT

MODEL = ROOT / "ranking" / "model.json"
INITIAL = [1., .25, .15, .1, .1, 0.]
ALIAS = {"belt":"courroie", "conveyor":"convoyeur", "light":"voyant", "panel":"panneau",
         "orange":"orange", "screen":"ecran", "blue":"bleu", "alarm":"alarme",
         "red":"rouge", "green":"vert", "signal":"signal", "sensor":"capteur",
         "roller":"galet", "drive":"moteur", "speed":"vitesse", "encoder":"codeur"}


def tokens(s):
    text = unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()
    return {ALIAS.get(w, w) for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text) if len(w)>2}


def features(q, text, score):
    a, b = tokens(q), tokens(text)
    codes = {w for w in a if any(c.isdigit() for c in w)}
    return [float(score), len(a & b)/max(1,len(a)), float(bool(codes & b)),
            float(bool(codes - b)), len(a & b)/max(1, len(b)), 1.]


def dot(w, x):
    return sum(i*j for i,j in zip(w,x, strict=True))


@lru_cache(maxsize=1)
def weights():
    return json.loads(MODEL.read_text(encoding="utf8"))["weights"]


def rerank(q, hits):
    mode = os.getenv("RERANK_MODE", "off")
    if mode == "off" or not hits:
        return hits
    if mode not in ("initial", "adapted"):
        raise ValueError("RERANK_MODE inconnu")
    w = INITIAL if mode == "initial" else weights()
    return sorted(hits, key=lambda h: dot(w, features(q, h.content, h.score)), reverse=True)


def metrics(rankings):
    ndcg = mrr = 0.
    for labels in rankings:
        def dcg(seq):
            return sum(v/math.log2(i+2) for i,v in enumerate(seq[:5]))
        ideal = dcg(sorted(labels, reverse=True))
        ndcg += dcg(labels)/ideal if ideal else 0.
        mrr += next((1/(i+1) for i,v in enumerate(labels[:10]) if v), 0.)
    if not rankings:
        raise ValueError("Aucune question")
    return {"nDCG@5": round(ndcg/len(rankings), 4), "MRR@10": round(mrr/len(rankings), 4)}
