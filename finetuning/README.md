# Étape 2 — Classement indicatif des brouillons MCP

Le RAG et Ollama continuent à produire les réponses sourcées. Le modèle Qwen/Qwen2.5-1.5B-Instruct adapté par LoRA reçoit seulement le titre et la description du brouillon. Il ne consulte aucun outil, ne modifie aucune priorité et ne valide aucun ticket.

Exemple de sortie attendue pour une rupture mécanique immobilisant toute la ligne

```json
{"category":"mecanique","priorite":"critique","bloquant":true}
```

Les catégories proposées sont mecanique, electrique, instrumentation et documentation. Les priorités reprennent celles du serveur MCP. Le booléen indique une interruption de production, même partielle. Le jeu pédagogique comprend 24 exemples synthétiques et 8 cas de validation. Ces conventions restent à valider avec les techniciens. Ne pas utiliser pour une décision de sécurité.

## Entraînement dans Colab

1. Importer [maintidoc.ipynb](maintidoc.ipynb) sur [Google Colab](https://colab.research.google.com/). Sélectionner un GPU T4 et exécuter les cellules dans l’ordre. Aucune clé MCP ni aucun fichier .env ne sont nécessaires.
2. Le notebook évalue le modèle de base, entraîne LoRA pendant cinq époques, recharge le meilleur adaptateur et compare les scores sur les mêmes exemples. Il fusionne ensuite les poids et recharge le modèle fusionné.
3. Télécharger maintidoc-lora.zip et conserver séparément le dossier modele_fusionne sur Drive avant de fermer la session. Le ZIP contient adaptateur et resultats.
4. Extraire les deux dossiers directement dans finetuning/ sur le PC. Vérifier la présence de finetuning/adaptateur/adapter_model.safetensors et de adapter_config.json.

## Utilisation locale

Depuis la racine du dépôt avec l’environnement MaintiDoc actif, installer les dépendances de l’inférence et relancer Streamlit. Démarrer PostgreSQL, Ollama et MCP selon le guide principal.

```powershell
python -m pip install "transformers>=4.56,<5" "peft>=0.17" "accelerate>=1.0"
python -m streamlit run app.py
```

Ouvrir un brouillon en mode agent et cliquer sur **Proposer un classement LoRA**. Le premier appel télécharge le modèle de base. Sans adaptateur, ce bouton reste masqué. La création conserve la validation nominative du technicien.

## Reproduction locale et vérification

Dans un environnement Python 3.11 séparé pour le SFT, depuis la racine du dépôt

```powershell
python -m unittest discover -s tests -p test_tri.py -v
cd finetuning
python -m pip install -r requirements.txt
python 01_evaluation_base.py
python 02_entrainement_lora.py
python 03_evaluation_adapte.py
python 04_fusion.py
```

Les scripts dérivent du TP Qwen-LoRA. Après une modification des scripts ou du corpus, régénérer le notebook avec `python finetuning/notebook.py` depuis la racine.

Les fichiers resultats/base.json, lora.json et fusionne.json contiennent les réponses brutes. Le fichier comparaison.md donne les écarts avant et après LoRA. Une réponse hors schéma échoue sur tous les champs. La validation sert également au choix du checkpoint. Chaque exemple pèse 12,5 points, ce qui limite les conclusions. Aucun score du TP de classification généraliste ne se transpose à ce corpus.

## Résultats Colab vérifiés

| Mesure stricte | Base | LoRA | Fusion |
|---|---:|---:|---:|
| Format conforme | 0/8 | 8/8 | 8/8 |
| Catégorie | 0/8 | 7/8 | 7/8 |
| Priorité | 0/8 | 6/8 | 5/8 |
| Bloquant | 0/8 | 8/8 | 8/8 |
| Trois champs corrects | 0/8 | 5/8 | 5/8 |

Le modèle de base échoue au contrôle du format sur les huit exemples. Le score strict ne mesure donc pas séparément la justesse des valeurs contenues dans ses réponses non conformes. Le taux exact après adaptation atteint 62,5 %.

La rupture de l’arbre principal est classée à tort en électrique au lieu de mécanique. Après fusion, la priorité de ce cas passe de critique à haute. Le score exact reste identique car la catégorie était déjà incorrecte.

[Base](resultats/base.json) · [LoRA](resultats/lora.json) · [Fusion](resultats/fusionne.json)

![Pertes sur les jeux d’entraînement et de validation](resultats/loss.png)
