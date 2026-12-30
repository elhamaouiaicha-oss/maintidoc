"""Regénérer le notebook autonome depuis les sources versionnées."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent
sources = {f.relative_to(root).as_posix(): f.read_text(encoding="utf8")
           for f in sorted([*root.glob("*.py"), *root.glob("data/*.jsonl"), root / "requirements.txt"])
           if f.name not in {"notebook.py", "__init__.py"}}
cells = []


def cell(text, kind="code"):
    item = dict(cell_type=kind, metadata={}, source=text.splitlines(True))
    if kind == "code":
        item.update(outputs=[], execution_count=None)
    cells.append(item)


cell("# MaintiDoc · Qwen et LoRA\nChoisir un GPU T4 puis exécuter les cellules dans l’ordre. Chaque initialisation crée un dossier temporaire.", "markdown")
cell("""from pathlib import Path
import os, sys, tempfile, subprocess
from google.colab import files
os.chdir(tempfile.mkdtemp(prefix="maintidoc-"))
print(Path.cwd())
def run(*args):
    subprocess.run([sys.executable, *args], check=True)
sources = """ + json.dumps(sources, ensure_ascii=False, indent=2) + """
for name, content in sources.items():
    path = Path(name)
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(content, encoding="utf8")
run("-m", "pip", "install", "-q", "-r", "requirements.txt")
run("-c", "import torch; assert torch.cuda.is_available(), 'Activer le GPU Colab'")""")
for name in sorted(sources):
    if name[0].isdigit():
        cell("## " + name[:-3].replace("_", " "), "markdown")
        cell(f'run("{name}")')
cell("""import shutil
for folder in ("adaptateur", "resultats"):
    shutil.copytree(folder, Path("export") / folder, dirs_exist_ok=True)
files.download(shutil.make_archive("maintidoc-lora", "zip", "export"))""")
cell("Le modèle fusionné reste dans modele_fusionne. Copiez ce dossier sur Drive avant la fin de la session pour le conserver.", "markdown")
book = dict(nbformat=4, nbformat_minor=4, metadata={"accelerator": "GPU",
            "kernelspec": {"name": "python3", "display_name": "Python 3"}}, cells=cells)
(root / "maintidoc.ipynb").write_text(json.dumps(book, ensure_ascii=False, indent=1), encoding="utf8")
