"""Fiches originales fictives. Ne jamais les appliquer à un équipement réel."""
from pathlib import Path
import json
import pymupdf as fitz

BASE = Path(__file__).parent
TOPICS = [
    "voyant orange", "voyant rouge", "voyant vert", "voyant bleu", "écran",
    "alarme sonore", "capteur de porte", "sélecteur", "bouton", "afficheur",
    "relais", "minuterie", "compteur", "module de communication", "voyant blanc",
    "courroie", "galet", "codeur", "moteur", "capteur de vitesse",
    "roulement", "guide", "tambour", "capteur de présence", "support",
    "tendeur", "chaîne", "réducteur", "bande", "capteur de position"]
EN = ["orange light", "red light", "green light", "blue light", "screen",
      "audible alarm", "door sensor", "selector", "button", "display", "relay",
      "timer", "counter", "communication module", "white light", "belt", "roller",
      "encoder", "drive", "speed sensor", "bearing", "guide", "drum", "presence sensor",
      "support", "tensioner", "chain", "gearbox", "belt surface", "position sensor"]
OBS = ["signal intermittent", "signal permanent", "état non renseigné",
       "état à confirmer", "écart signalé"]


def corpus():
    for i, topic in enumerate(TOPICS):
        family = "panneau" if i < 15 else "convoyeur"
        code = ("PAN" if i < 15 else "CV") + f"-{i+1:02}"
        yield dict(code=code, family=family, topic=topic, en=EN[i],
                   text=f"Simulation {code}. Famille {family}. Repère : {topic}. "
                        f"Observation fictive : {OBS[i%5]}. Référence de suivi : DEMO-{100+i}. "
                        "Demander le modèle exact et une photographie du repère avant toute interprétation. "
                        "Ce scénario ne donne aucune consigne de réparation ni autorisation de redémarrage.")


def generate():
    folder = BASE / "demo"
    folder.mkdir(exist_ok=True)
    for row in corpus():
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((46,65), "MAINTIDOC    /    SIMULATION    /    V1", fontsize=15)
        page.insert_text((46,120), row["code"] + "   " + row["topic"], fontsize=23)
        page.insert_textbox((46,165,540,350),row["text"],fontsize=14,lineheight=1.5)
        page.insert_text((46,450),"Document pédagogique fictif - sans validité technique.",fontsize=13)
        doc.save(folder / (row["code"] + ".pdf"))
        doc.close()
    (BASE/"corpus.json").write_text(json.dumps(list(corpus()), ensure_ascii=False, indent=2), encoding="utf8")


if __name__ == "__main__":
    generate()
