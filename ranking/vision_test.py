"""Comparaison bilingue sur une seule capture de démonstration."""
import json
from pathlib import Path
from maintidoc import models

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    image, = models.clip_embed_images([root.parent / "docs/telegram-panneau.jpg"])
    prompts = ["panneau électrique avec un voyant orange", "une plage avec des palmiers",
               "electrical panel with an orange light", "a beach with palm trees"]
    vectors = models.clip_embed_texts(prompts)
    scores = [round(sum(a*b for a,b in zip(image,v,strict=True)),5) for v in vectors]
    if not (scores[0]>scores[1] and scores[2]>scores[3]):
        raise ValueError(scores)
    print(scores)
    (root/"vision.json").write_text(json.dumps(dict(zip(prompts,scores)),ensure_ascii=False,indent=2),encoding="utf8")
