"""Avis local facultatif. Aucun accès aux outils MCP."""
from functools import lru_cache
from pathlib import Path

from finetuning.schema import BASE, messages, parse

ADAPTER = Path(__file__).resolve().parents[1] / "finetuning" / "adaptateur"


def disponible():
    return all((ADAPTER / f).is_file() for f in ("adapter_config.json", "adapter_model.safetensors"))


@lru_cache(maxsize=1)
def charger():
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(BASE)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    base = AutoModelForCausalLM.from_pretrained(BASE, dtype="auto").to(device)
    return tokenizer, PeftModel.from_pretrained(base, str(ADAPTER)).eval()


def generer(texte):
    import torch

    tokenizer, model = charger()
    prompt = tokenizer.apply_chat_template(messages(texte), tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(prompt, return_tensors="pt", add_special_tokens=False).to(model.device)
    taille = inputs["input_ids"].shape[1]
    if taille > 1024:
        raise ValueError("Brouillon trop long")
    with torch.inference_mode():
        output = model.generate(**inputs, max_new_tokens=64, do_sample=False,
                                pad_token_id=tokenizer.eos_token_id)
    return tokenizer.decode(output[0, taille:], skip_special_tokens=True)


def suggerer(brouillon):
    if brouillon.get("statut") != "brouillon" or not disponible():
        return None
    texte = f"{brouillon['titre']} — {brouillon['description']}"
    return parse(generer(texte))
