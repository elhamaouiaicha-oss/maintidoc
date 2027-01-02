# MaintiDoc en démonstration

Le technicien consulte les documents de son groupe et l’historique fictif. Il contrôle les extraits et décide si un ticket doit être créé. L’assistant ne commande aucun appareil. Les fiches pédagogiques ne doivent servir à aucune décision de maintenance réelle.

## Démarrer sur le poste Windows déjà configuré

Dans le terminal PowerShell du dossier contenant app.py, ouvrir Docker Desktop et Ollama, puis exécuter ces commandes après un redémarrage.

~~~powershell
docker compose up -d
.\start-local.ps1
.\copy-key.ps1
~~~

Ouvrir http://127.0.0.1:8501 et coller la clé personnelle dans la barre latérale. Vider ensuite le presse-papiers avec Set-Clipboard -Value ' '. Par défaut, la clé est celle de technicien. Pour ajouter un PDF autorisé, utiliser .\copy-key.ps1 local et se reconnecter. Le profil lecteur ne voit que les documents publics. Ne jamais envoyer les clés, les journaux ou .local sur GitHub. Toute personne ayant accès au fichier accounts.json peut utiliser tous les rôles. Réserver ce poste à un administrateur.

Le lanceur ignore les ports occupés. Consulter .local/*.err.log en cas de panne. PostgreSQL doit correspondre au PG_DSN de .env, ici sur le port 5434. Ollama doit proposer qwen2.5:7b et qwen2.5vl:7b. Prévoir des délais sur CPU. Après modification du corpus, si une synchronisation échoue, lancer .\.venv\Scripts\python -m maintidoc.qindex.

## Démonstration

1. Choisir un PDF et demander « Quel est le sujet de cette page ? Cite la source. » Comparer le passage à l’original.
2. Retirer le filtre documentaire. Dans le panneau d’historique, rechercher CONVOYEUR-02.
3. Avec une photo autorisée, demander « Que voit-on sur PANNEAU-CMD-03 ? Consulte les dernières interventions. » Une vue ambiguë doit amener à demander des précisions. L’historique est distinct du constat visuel.
4. Retirer la photo. En mode agent, écrire « Consulte l’historique de CONVOYEUR-02 et prépare un ticket pour la courroie détendue. » Relire le brouillon. Tester le classement LoRA. Cette suggestion expérimentale ne modifie pas la priorité. Annuler pour éviter toute création.
5. Se déconnecter et utiliser .\copy-key.ps1 lecteur pour contrôler les restrictions.

## Telegram privé

Pour associer le bot depuis le terminal, lancer python -m maintidoc.pair, coller le jeton en saisie masquée et envoyer la commande complète affichée en privé au bot. Cette commande lance aussi le bot. Ne pas lancer de deuxième instance. /lora suivi du numéro du brouillon propose un avis sans changer la priorité.

Autre méthode manuelle — créer un bot avec BotFather et obtenir son identifiant utilisateur numérique personnel Telegram. Copier docs/telegram.example.json vers .local/telegram.json et remplacer les deux valeurs fictives uniquement dans la copie locale. La clé du bot et la clé MaintiDoc sont distinctes. Ne jamais partager le jeton. Réserver le compte technicien à une seule personne et utiliser un compte distinct pour chaque autre utilisateur. Telegram transmet les messages et photos à un service externe. Utiliser uniquement des données de démonstration autorisées.

Avec les services déjà actifs, lancer .\.venv\Scripts\python -m maintidoc.bot dans un terminal dédié. Arrêter avec Ctrl+C. Pour un démarrage groupé, utiliser .\start-local.ps1 -Telegram une seule fois.

~~~text
/start
/ask Quel document décrit le convoyeur ?
/history CONVOYEUR-02
/tickets CONVOYEUR-02
/create_ticket CONVOYEUR-02 | Courroie | Signalement fictif
/lora BRO-XXXXXXXX
/review BRO-XXXXXXXX
/cancel BRO-XXXXXXXX
~~~

Envoyer une photo avec /analyze et la question en légende. Remplacer BRO-XXXXXXXX par la référence reçue. /approve crée effectivement le ticket après relecture. Ne pas utiliser cette commande durant un simple test de consultation.

## Architecture et limites

PyMuPDF et LlamaIndex alimentent PostgreSQL avec pgvector. Tesseract est utilisé pour l’OCR. BGE-M3 encode le texte. CLIP représente les images. CLIP_TEXT_MODEL utilise sentence-transformers/clip-ViT-B-32-multilingual-v1 par défaut. Une valeur vide réutilise le modèle image pour le texte. Qdrant embarqué réplique les passages. PostgreSQL filtre les droits. LangGraph orchestre observation, recherche, vérification des références et historique photo. Une référence existante ne garantit pas que le passage justifie chaque phrase. Un graphe MCP distinct attend la validation humaine avec interrupt, puis reprend avec Command après vérification de la signature. Le cache mémoire borné peut être reconstruit depuis le brouillon. Le serveur MCP conserve les brouillons sur disque, vérifie les droits et la preuve signée avant décision. Utiliser une seule instance MCP par stockage. Streamlit appelle les modules locaux. Telegram utilise FastAPI sur 8011 avec authentification Bearer et quota.

Les 30 fiches de ranking/demo couvrent panneaux et convoyeurs. Elles sont fictives. Avant tout usage métier, obtenir les droits et versions des manuels, vérifier les groupes, faire annoter les questions et les passages par des techniciens et réserver des documents distincts pour le test.

Le reclassement bilingue léger utilise 960 paires synthétiques. Sur 24 questions réservées, sans reclassement et avec le modèle initial, nDCG@5 et MRR@10 valent 0,9583. Après adaptation, ils atteignent respectivement 0,9328 et 0,9250. RERANK_MODE reste donc à off. Les valeurs initial et adapted permettent de reproduire la comparaison. Ce test diffère de la classification LoRA des tickets.

La dernière exécution de ranking/benchmark.json mesure 114 succès dans les cinq premiers sur 120 recherches et 30 refus attendus. La médiane de 37,35 ms et le P95 de 63,9 ms excluent l’encodage et la génération. Les 20,73 s du lot incluent l’encodage en lots sur modèle déjà chargé. Le pic de 1 622 Mio concerne le processus Python, y compris l’import préalable des références. Ces mesures dépendent du poste et des documents visibles.

### Reproduire les mesures depuis le dépôt Windows

Exécuter dans l’environnement Python du projet avec la base locale active, les clés initialisées et les fiches de démonstration indexées. Les rapports sont réécrits localement.

~~~powershell
python -m ranking.audit
python -m ranking.vision_test
python -m ranking.manuals --index
python -m ranking.benchmark
python -m ranking.citation_pilot
python -m pytest -q
~~~

L’import vérifie les empreintes SHA-256 et conserve les PDF dans le répertoire privé data/secure/manuals. Seul le texte des pages PDF 59 et 80 du [guide DOE, édition 3](https://www.energy.gov/sites/default/files/2020/04/f74/omguide_complete_w-eo-disclaimer.pdf) et de la page 1 de la [fiche MSHA BP-49](https://arlweb.msha.gov/S%26HINFO/bpcards/conveyor/BP-49.pdf) est indexé dans le groupe atelier. Ces publications générales ne permettent pas de déduire le sens du voyant H2 d’une machine donnée.

Le pilote Ollama requiert llama3.2:3b et interroge deux pages fixes. Il vérifie la valeur DEMO, la page, le document et l’extrait du PDF. La pertinence des autres réponses exige une revue indépendante.

~~~powershell
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m ranking.benchmark
~~~

## Déploiement Docker distinct

Créer les comptes avec python -m maintidoc.access depuis l’environnement installé. Définir MD_PASSWORD avec un secret aléatoire alphanumérique durable dans .local/compose.env. Garder la même valeur pour le volume PostgreSQL. Ollama doit être accessible depuis Docker Desktop via host.docker.internal. Prévoir de l’espace pour PyTorch et les modèles.

~~~powershell
docker compose --env-file .local/compose.env -f compose.stack.yml up --build -d
~~~

Ajouter --profile telegram avant up uniquement après configuration, sans autre bot actif. Web sur 8502 et API sur 8012. Volumes distincts de la base locale, réimporter les PDF. Les poids LoRA sont montés en lecture seule depuis finetuning/adaptateur. Le modèle de base est téléchargé au premier classement. La construction CPU et le démarrage des cinq services ont été vérifiés sur Windows avec Docker Desktop. Les essais ont confirmé la santé de Streamlit, la consultation des documents, les trois interventions de PANNEAU-CMD-03 via MCP, les réponses HTTP de Qdrant et Ollama et la présence de l’adaptateur. L’inférence LoRA a été testée sous Windows. Le bot reste lancé sous Windows pendant ces essais, sans activer le profil Telegram dans Docker.


## Relecture des passages et nouvel entraînement

Dans la barre latérale du compte technicien ou administrateur, activer « Relire les exemples de recherche ». Le jeu d’entraînement contient 96 questions et celui de validation 24, avec dix passages candidats par question. Pour chaque question, lire les dix passages et cocher tous ceux qui permettent d’y répondre. Si aucun ne convient, laisser les dix cases vides et commenter le problème. Confirmer puis enregistrer. Pour corriger une décision, inclure les questions déjà relues. Le téléchargement JSONL contient les deux jeux et peut inclure les commentaires privés. Conserver le fichier hors Git.

Les décisions restent dans data/secure/reviews.sqlite3. Elles sont liées au contenu exact des exemples et au compte connecté. Une relecture valide la pertinence du passage pour la question. Les fiches restent fictives. Une expertise métier et des manuels autorisés restent nécessaires. Le compte technicien partagé ne distingue pas plusieurs personnes.

Une fois la totalité des deux jeux relue, exécuter depuis la racine du dépôt local dans le même environnement que l’interface.

~~~powershell
python -m ranking.train --reviewed
~~~

Le programme refuse un jeu incomplet et écrit les paires relues et le modèle expérimental dans data/secure. Il conserve le modèle et les scores d’origine. Comparer les trois résultats avant de décider de changer la configuration. L’option concerne le reclassement des passages documentaires. Le classificateur LoRA des tickets reste indépendant.


## Contrôle avant démonstration

La commande python -m maintidoc.check vérifie les services locaux. Ajouter --docker pour viser les ports 8502 et 8012. Les contrôles Ollama et adaptateur portent sur le poste hôte. Ils ne lancent aucune inférence.

Si Docker est vide et que les 30 fiches fictives sont déjà indexées sous Windows, exécuter python -m ranking.seed_docker depuis le dépôt sur le poste. Cette opération ajoute uniquement les fiches pédagogiques et leurs vecteurs, ignore les identifiants existants et resynchronise Qdrant. Les décisions de relecture et les tickets restent propres à chaque installation.


## Inventaire et relecture

Dans Streamlit, le compte administrateur peut sélectionner « Manuel métier » pendant le chargement d’un PDF, indiquer la provenance, la famille et la version, puis confirmer les droits du groupe choisi. L’inventaire indique les documents déclarés et indexés. L’administrateur doit contrôler les autorisations et éviter les doublons entre éditions. Les fichiers déjà indexés sans déclaration ne sont pas comptés.

Dans « Relire les exemples de recherche », le technicien peut télécharger la fiche correspondant à chaque passage avant de décider. Les deux barres de progression comptent uniquement les décisions enregistrées pour les données actuelles. Une modification d’une question ou de ses candidats impose une nouvelle relecture.

## Vérification des citations sans page imposée

Pour reproduire cet essai sur le poste Windows, utiliser les 30 fiches indexées, Qdrant local synchronisé et le modèle Ollama llama3.2:3b.

~~~powershell
$env:QDRANT_URL = "local"
python -m ranking.chain
~~~

Chaque question donne le code de la fiche, sans sa valeur de suivi. Le moteur recherche trois passages. Seules les fiches fictives parmi ces résultats sont présentées au modèle. Le rang indiqué est celui obtenu après ce filtre. Le contrôle compare le code DEMO, le nom, la page et l’extrait cité au PDF original. Les six essais ont réussi. Le premier a pris 190,23 s avec le chargement initial et les suivants entre 22,45 et 25,42 s. Ces mesures concernent une recherche textuelle ciblée. Elles ne couvrent ni les photos, ni les questions ouvertes, ni une évaluation de Qwen.


## Import des manuels FIST

Le poste Windows utilise le groupe atelier. Les 32 PDF du [Bureau of Reclamation](https://www.usbr.gov/power/data/fist_pub.html) restent dans data/secure/fist, hors Git. Le catalogue ranking/fist.json répertorie les titres, les éditions, les URL et les empreintes SHA-256. Les éditions les plus anciennes datent de 1991. Vérifier les droits applicables avant toute redistribution et la pertinence des éditions avant usage. Le corpus ne doit pas servir de procédure opérationnelle.

Depuis le dépôt avec les dépendances de requirements.txt, les comptes locaux et PostgreSQL initialisés, exécuter sous un compte administrateur autorisé pour ce corpus. La commande déclare ces sources pour le groupe atelier. Le téléchargement est évité quand le PDF existe déjà. Le script refuse une édition différente et ne remplace pas un document existant.

~~~powershell
$env:QDRANT_URL = "local"
python -m ranking.fist
python -m ranking.check_fist
~~~

Cet import spécifique utilise PyMuPDF pour le texte, sans extraction des images ni OCR. Les pages comportant moins de 40 caractères extraits ou certaines mentions de droits de tiers sont exclues. Le vecteur BGE-M3 de chaque page encode le titre abrégé et jusqu’à 14 mots-clés TF-IDF. Le passage textuel complet normalisé est conservé dans PostgreSQL. La recherche littérale dans Streamlit retrouve une expression même si elle ne figure pas dans les mots-clés.

Le contrôle compare chaque passage au texte extrait et vérifie, pour chaque volume, la consultation d’une page et une recherche par vecteur dans pgvector et Qdrant avec les deux profils. Il vérifie les droits et l’intégrité des données. La pertinence des réponses sur ces manuels reste à évaluer séparément.
