"""Étape 2 : fine-tuning SFT avec LoRA et sauvegarde de l'adaptateur."""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from datasets import load_dataset
from peft import LoraConfig
from transformers import set_seed
from trl import SFTConfig, SFTTrainer

from commun import ADAPTATEUR, BF16, RESULTATS, TRAIN_FILE, VAL_FILE, charger

set_seed(42)
donnees = load_dataset("json", data_files={"train": TRAIN_FILE, "validation": VAL_FILE})


def vers_prompt_completion(exemple):
    messages = exemple["messages"]
    return {"prompt": messages[:-1], "completion": messages[-1:]}


donnees = donnees.map(vers_prompt_completion, remove_columns=["messages"])
tokenizer, model = charger()

peft_config = LoraConfig(
    r=16,
    lora_alpha=32,
    lora_dropout=0.05,
    target_modules="all-linear",
    task_type="CAUSAL_LM",
)

args = SFTConfig(
    output_dir="./checkpoints",
    num_train_epochs=5,
    per_device_train_batch_size=4,
    per_device_eval_batch_size=4,
    gradient_accumulation_steps=2,
    learning_rate=2e-4,
    lr_scheduler_type="cosine",
    warmup_ratio=0.1,
    logging_steps=1,
    eval_strategy="epoch",
    save_strategy="epoch",
    save_total_limit=2,
    load_best_model_at_end=True,
    metric_for_best_model="eval_loss",
    greater_is_better=False,
    bf16=BF16,
    use_cpu=not __import__("torch").cuda.is_available(),
    max_length=512,
    completion_only_loss=True,
    seed=42,
    report_to="none",
)

trainer = SFTTrainer(
    model=model,
    args=args,
    train_dataset=donnees["train"],
    eval_dataset=donnees["validation"],
    processing_class=tokenizer,
    peft_config=peft_config,
)
trainer.model.print_trainable_parameters()
trainer.train()

trainer.save_model(ADAPTATEUR)
tokenizer.save_pretrained(ADAPTATEUR)

# Courbe de loss
logs = trainer.state.log_history
train_pts = [(h["epoch"], h["loss"]) for h in logs if "loss" in h]
eval_pts = [(h["epoch"], h["eval_loss"]) for h in logs if "eval_loss" in h]

os.makedirs(RESULTATS, exist_ok=True)
plt.figure(figsize=(7, 4))
plt.plot(*zip(*train_pts), label="entraînement", alpha=0.7)
plt.plot(*zip(*eval_pts), marker="o", label="validation")
plt.xlabel("epoch")
plt.ylabel("loss")
plt.legend()
plt.grid(alpha=0.3)
plt.savefig(f"{RESULTATS}/loss.png", dpi=150, bbox_inches="tight")

for epoch, perte in eval_pts:
    print(f"epoch {epoch:.0f} : eval_loss = {perte:.4f}")
print(f"Adaptateur sauvegardé dans {ADAPTATEUR}")
