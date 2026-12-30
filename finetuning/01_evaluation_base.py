"""Étape 1 : évaluation du modèle de base (résultat de référence)."""
from commun import charger, evaluer

tokenizer, model = charger()
evaluer(model, tokenizer, "base")
