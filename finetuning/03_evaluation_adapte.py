"""Étape 3 : rechargement de l'adaptateur, évaluation et comparaison avant/après."""
import json

from peft import PeftModel

from commun import ADAPTATEUR, RESULTATS, charger, evaluer

tokenizer, base_model = charger()
model = PeftModel.from_pretrained(base_model, ADAPTATEUR)
model.eval()
apres = evaluer(model, tokenizer, "lora")

with open(f"{RESULTATS}/base.json", encoding="utf-8") as f:
    avant = json.load(f)["scores"]

lignes = ["| Critère | Base | Après LoRA | Écart (points) |", "|---|---|---|---|"]
for k in avant:
    ecart = (apres[k] - avant[k]) * 100
    lignes.append(f"| {k} | {avant[k]:.0%} | {apres[k]:.0%} | {ecart:+.0f} |")
tableau = "\n".join(lignes)

with open(f"{RESULTATS}/comparaison.md", "w", encoding="utf-8") as f:
    f.write("# Comparaison avant / après fine-tuning\n\n" + tableau + "\n")
print("\n" + tableau)
