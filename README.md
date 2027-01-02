# MaintiDoc

Assistant de démonstration pour les techniciens de maintenance. Une question ou une photo peut être rapprochée de passages d’un PDF et de l’historique des interventions. Le technicien relit le brouillon et décide de créer ou d’annuler le ticket. L’application ne commande aucun équipement.

[Guide utilisateur](docs/guide.md) · [Architecture et limites](NOTE_TECHNIQUE.md) · [Expérience LoRA](finetuning/README.md)

## MaintiDoc en action sur Telegram

Sur une image de démonstration générée, **Qwen-VL identifie le voyant orange H2**. MaintiDoc consulte ensuite l’historique de PANNEAU-CMD-03 via MCP. Les trois interventions sont datées et référencées. La signification du voyant reste à confirmer dans le manuel.

| Photo et question envoyées avec `/analyze` | Réponse de MaintiDoc et historique MCP |
| --- | --- |
| ![Panneau PANNEAU-CMD-03 avec le voyant H2 orange et la question du technicien](docs/telegram-panneau.jpg) | ![Réponse Telegram montrant le voyant orange H2 et les interventions INT-0122, INT-0117 et INT-0101](docs/telegram-vision-mcp.png) |

### Du brouillon au ticket

Ces deux captures montrent des essais distincts. La commande `/lora` propose un classement sans modifier le brouillon. La commande `/approve` enregistre la décision du technicien.

| Avis LoRA sur une panne de convoyeur | Validation humaine d’un autre brouillon |
| --- | --- |
| ![LoRA suggère la catégorie mécanique, une priorité critique et un blocage](docs/telegram-lora.png) | ![Le technicien approuve le brouillon BRO-4F962F89 et obtient le ticket TCK-0003](docs/telegram-validation.png) |

## Architecture

~~~mermaid
flowchart TD
  W[Streamlit] --> G[LangGraph]
  T[Telegram] --> A[FastAPI]
  A --> G
  G --> V[Qwen-VL via Ollama]
  G --> R[LangChain et recherche documentaire]
  R --> D[PostgreSQL et Qdrant]
  G --> M[MCP et historique]
  M --> B[Brouillon]
  B --> L[Avis LoRA facultatif]
  B --> H{Décision humaine}
  H -->|Validation| C[Ticket créé]
  H -->|Annulation| X[Annulé]
~~~

## Installer sur Windows

Prévoir Python 3.11, Docker Desktop, Ollama et, pour les scans, Tesseract avec les langues française et anglaise. Les téléchargements de modèles nécessitent de l’espace disque. Depuis la racine du dépôt, dans PowerShell, exécuter les commandes suivantes.

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d
ollama pull qwen2.5:7b
ollama pull qwen2.5vl:7b
.\start-local.ps1
.\copy-key.ps1 local
~~~

Le port PostgreSQL du dépôt est 5433. Sur le poste de démonstration il est déjà configuré sur 5434. Conserver le fichier .env existant et vérifier sa correspondance avec docker-compose.yml. Réserver la configuration de développement à une machine de confiance.

Ouvrir [Streamlit](http://127.0.0.1:8501), coller la clé administrateur dans la barre latérale et indexer un PDF autorisé. Le [PDF d’essai](data/samples/attention_is_all_you_need.pdf) permet de tester les tableaux et figures. Pour charger les fiches fictives sans écraser de documents métier, utiliser une base de démonstration et exécuter les deux premières commandes ci-dessous. Se reconnecter comme technicien avec la troisième.

~~~powershell
.\.venv\Scripts\python -m ranking.index_demo
.\.venv\Scripts\python -m maintidoc.qindex
.\copy-key.ps1 technicien
~~~

Les poids LoRA, les jetons et les bases locales restent hors Git. Suivre le [guide LoRA](finetuning/README.md) pour installer l’adaptateur et le [guide de déploiement](docs/guide.md) pour Telegram et Docker. Une installation sans adaptateur ne permet pas de classer les brouillons.

## Résultats reproductibles

Sur huit cas de validation synthétiques, les trois champs doivent être simultanément corrects pour compter une réponse exacte. Le score nul du modèle de base reflète le contrôle strict du JSON.

| Version | JSON valide | Catégorie | Priorité | Bloquant | Exact |
|---|---:|---:|---:|---:|---:|
| [Base](finetuning/resultats/base.json) | 0/8 | 0/8 | 0/8 | 0/8 | 0/8 |
| [Adaptateur LoRA](finetuning/resultats/lora.json) | 8/8 | 7/8 | 6/8 | 8/8 | 5/8 |
| [Modèle fusionné](finetuning/resultats/fusionne.json) | 8/8 | 7/8 | 5/8 | 8/8 | 5/8 |

### Manuels de maintenance

L’installation Windows comprend 32 volumes du [catalogue FIST du Bureau of Reclamation](https://www.usbr.gov/power/data/fist_pub.html) en anglais. Le [rapport de contrôle](ranking/fist-check.json) recense 10 volumes de mécanique et 22 d’électricité. Le texte de 1 700 pages sur 1 733 a été indexé dans le groupe atelier. Voir le [catalogue des éditions](ranking/fist.json) et les [instructions d’import](docs/guide.md). Les PDF restent hors du dépôt.

Dans Streamlit, sélectionner FIST 3-4 et chercher « motor » dans « Retrouver une expression dans ce manuel ». Les liens renvoient aux pages du PDF officiel. Ces références historiques et générales ne constituent pas les notices constructeur des machines fictives.

### Deux essais dans Streamlit sur FIST 3-30

Après l’import, sélectionner **FIST 3-30 – Transformer Maintenance** sans joindre de photo. Les questions sont en français et le manuel est en anglais. Les numéros de page renvoient au [PDF officiel](https://www.usbr.gov/power/data/fist/fist3_30/fist3_30.pdf).

| Mode | Question à poser | Réponse observée avec Qwen2.5 7B |
|---|---|---|
| RAG simple | Quelle est la durée de vie moyenne d’un transformateur GSU selon le manuel ? Cite la source et la page. | Le modèle retrouve une estimation de **20 à 25 ans** sous les hypothèses de charge, de température et d’entretien décrites [page 7](https://www.usbr.gov/power/data/fist/fist3_30/fist3_30.pdf#page=7). |
| Agent LangChain | Consulte les pages 7 et 9 du manuel FIST 3-30. Que signifient les abréviations A, FA, O, FO et W concernant le refroidissement des transformateurs ? Cite les sources au format [S1], [S2]. | L’agent cite la [page 9](https://www.usbr.gov/power/data/fist/fist3_30/fist3_30.pdf#page=9) et identifie l’air (A), l’air forcé (FA), l’huile (O), la circulation forcée d’huile (FO) et l’échangeur eau/huile (W). |

**Limite observée.** Lors du premier essai sur le refroidissement, sans indication de page, l’agent a retrouvé cinq passages mais le contrôle des citations a rejeté la réponse. Le second essai montre que l’agent sait exploiter une page indiquée. Sa capacité à retrouver seul cette page reste à améliorer.

### Résultats des contrôles locaux

Les mesures de recherche et de génération ci-dessous précèdent l’ajout des volumes FIST. Elles portent sur les fiches pédagogiques.

| Contrôle | Résultat | Portée |
|---|---|---|
| [Recherche documentaire](ranking/benchmark.json) | 114/120 dans le top 5, dont 23/24 en validation | 109 premiers résultats correspondent à la fiche attendue et au texte de la page |
| Accès lecteur | 30/30 refus attendus | Fiches du groupe atelier |
| [Citations générées](ranking/citations.json) | 2/2 références exactes | Deux pages imposées à Llama 3.2 3B via Ollama |
| [Recherche et génération](ranking/chain.json) | 6/6 références vérifiées | Une question avec identifiant par fiche de validation, sans page imposée, avec Llama 3.2 3B |
| [CLIP multilingue](ranking/vision.json) | Le texte décrivant le panneau obtient le meilleur score en français et en anglais | Une capture comparée à deux descriptions par langue |
| [Audit automatique](ranking/audit.json) | 960 paires d’entraînement et 240 de validation contrôlées | Fiches fictives, relecture humaine distincte |

Le [guide technique](docs/guide.md) décrit les mesures de latence et de mémoire, les deux publications techniques complémentaires et les commandes de reproduction. Ces essais ne valident aucun diagnostic industriel.

Le [reclassement expérimental](ranking/model.json) reste désactivé. Sur 24 questions, le nDCG@5 passe de 0,9583 à 0,9328 après adaptation. La relecture humaine des exemples est en cours.

## Vérifier le poste

~~~powershell
.\.venv\Scripts\python -m maintidoc.check
.\.venv\Scripts\python -m pytest -q
~~~

Le contrôle interroge les services actifs en lecture seule. Les tests automatisés utilisent notamment un serveur MCP temporaire et des doubles de modèles. La démonstration utilise 30 fiches fictives, deux familles et un historique simulé. La validation sur des manuels industriels autorisés et des photos de terrain reste à faire.

## Aperçu de la recherche documentaire

![Question sur l’article de démonstration dans Streamlit](docs/demo_streamlit.png)
