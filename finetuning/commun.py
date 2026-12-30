"""Configuration et évaluation partagées par toutes les étapes."""
import json
import os

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from schema import BASE, CLES, parse
ADAPTATEUR = "./adaptateur"
FUSIONNE = "./modele_fusionne"
TRAIN_FILE = "data/train.jsonl"
VAL_FILE = "data/val.jsonl"
RESULTATS = "resultats"


DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
BF16 = DEVICE == "cuda" and torch.cuda.is_bf16_supported()
DTYPE = torch.bfloat16 if BF16 else torch.float32


def charger(chemin=BASE):
    """Charge le tokenizer et le modèle depuis un nom Hugging Face ou un dossier."""
    tokenizer = AutoTokenizer.from_pretrained(chemin)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    model = AutoModelForCausalLM.from_pretrained(chemin, dtype=DTYPE).to(DEVICE)
    model.eval()
    return tokenizer, model


def evaluer(model, tokenizer, nom):
    """Évalue le modèle sur la validation et enregistre resultats/<nom>.json."""
    with open(VAL_FILE, encoding="utf-8") as f:
        exemples = [json.loads(ligne) for ligne in f if ligne.strip()]

    ok = {"schema_valide": 0, **{k: 0 for k in CLES}, "exact": 0}
    details = []
    for exemple in exemples:
        messages = exemple["messages"]
        attendu = json.loads(messages[-1]["content"])
        texte = tokenizer.apply_chat_template(
            messages[:-1], tokenize=False, add_generation_prompt=True
        )
        entree = tokenizer(texte, return_tensors="pt", add_special_tokens=False).to(DEVICE)
        with torch.no_grad():
            sortie = model.generate(
                **entree,
                max_new_tokens=64,
                do_sample=False,
                pad_token_id=tokenizer.pad_token_id,
            )
        brut = tokenizer.decode(
            sortie[0][entree["input_ids"].shape[1]:], skip_special_tokens=True
        )
        pred = parse(brut)

        bons = {k: pred is not None and pred.get(k) == attendu[k] for k in CLES}
        ok["schema_valide"] += pred is not None
        for k in CLES:
            ok[k] += bons[k]
        ok["exact"] += all(bons.values())

        details.append({"tache": messages[1]["content"], "attendu": attendu, "reponse": brut})
        print("*" * 50)
        print("Tâche   :", messages[1]["content"])
        print("Attendu :", attendu)
        print("Prédit  :", pred if pred is not None else brut)

    scores = {k: v / len(exemples) for k, v in ok.items()}
    print(f"\n=== {nom} ({len(exemples)} exemples) ===")
    for k, v in scores.items():
        print(f"  {k:<12}: {v:.0%}")

    os.makedirs(RESULTATS, exist_ok=True)
    with open(f"{RESULTATS}/{nom}.json", "w", encoding="utf-8") as f:
        json.dump({"scores": scores, "details": details}, f, indent=2, ensure_ascii=False)
    return scores
