"""Contrôles de démonstration en lecture seule, sans sortie de secrets."""
import sys
import httpx
from . import access, tri
from .config import settings


def main():
    docker = "--docker" in sys.argv
    api = "http://127.0.0.1:" + ("8012" if docker else "8011")
    web = "http://127.0.0.1:" + ("8502" if docker else "8501")
    failures = []
    def check(name, fn):
        try:
            ok = fn()
        except Exception:
            ok = False
        print(("OK" if ok else "À vérifier"), "-", name)
        if not ok:
            failures.append(name)

    with httpx.Client(timeout=15,trust_env=False) as client:
        def request(route, user):
            key = access.config()["accounts"][user]["token"]
            return client.get(api+route,headers={"Authorization":"Bearer "+key})
        check("Streamlit",lambda:client.get(web+"/_stcore/health").text.strip()=="ok")
        check("API sans clé refusée",lambda:client.get(api+"/documents").status_code==401)
        check("Accès PostgreSQL",lambda:request("/documents","technicien").status_code==200)
        check("Documents visibles pour le technicien",lambda:bool(request("/documents","technicien").raise_for_status().json()))
        history="/history/PANNEAU-CMD-03"
        check("Historique MCP",lambda:request(history,"technicien").raise_for_status().json()["equipement"]=="PANNEAU-CMD-03")
        check("Historique refusé au lecteur",lambda:request(history,"lecteur").status_code==403)
        check("Fichiers LoRA sur le poste",tri.disponible)
        def installed():
            names={m["name"] for m in client.get(settings.ollama_host.rstrip("/")+"/api/tags").raise_for_status().json()["models"]}
            return {settings.llm_model,settings.vlm_model} <= names
        check("Modèles Ollama sur le poste",installed)
    return int(bool(failures))


if __name__=="__main__":
    sys.exit(main())
