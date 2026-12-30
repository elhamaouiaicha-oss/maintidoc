"""Étape 4 : fusion de l'adaptateur avec le modèle de base et vérification."""
from peft import PeftModel

from commun import ADAPTATEUR, FUSIONNE, charger, evaluer

tokenizer, base_model = charger()
fusionne = PeftModel.from_pretrained(base_model, ADAPTATEUR).merge_and_unload()
fusionne.save_pretrained(FUSIONNE)
tokenizer.save_pretrained(FUSIONNE)
print(f"Modèle fusionné sauvegardé dans {FUSIONNE}")
del fusionne, base_model

# Rechargement sans PEFT pour vérifier que le modèle fusionné fonctionne seul
tokenizer, model = charger(FUSIONNE)
evaluer(model, tokenizer, "fusionne")
