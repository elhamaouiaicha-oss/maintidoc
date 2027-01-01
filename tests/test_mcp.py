"""Tests de l'Étape 3 : serveur MCP réel (sous-processus), client, et agent LangChain.

Le LLM est scripté (pas besoin d'Ollama) ; le serveur MCP, lui, est le vrai.
"""
import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from langchain.agents import create_agent
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

RACINE = Path(__file__).resolve().parent.parent


def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def serveur(tmp_path_factory):
    donnees = tmp_path_factory.mktemp("data")
    shutil.copy(RACINE / "data" / "interventions.json", donnees)
    port = _port_libre()
    from maintidoc import access
    old = access.STORE
    access.STORE = donnees / "accounts.json"
    access.initialize()
    env = {**os.environ, "MAINTIDOC_KEYS": str(access.STORE), "MAINTIDOC_DATA_DIR": str(donnees), "MCP_PORT": str(port)}
    proc = subprocess.Popen([sys.executable, "-m", "maintidoc.mcp_server"], cwd=RACINE, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(400):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    else:
        proc.kill()
        pytest.fail("le serveur MCP ne démarre pas")
    old_url = os.environ.get("MCP_URL")
    os.environ["MCP_URL"] = f"http://127.0.0.1:{port}/mcp"
    import importlib
    import maintidoc.mcp_client as client
    importlib.reload(client)
    yield client, donnees
    access.STORE = old
    if old_url:
        os.environ["MCP_URL"] = old_url
    else:
        os.environ.pop("MCP_URL", None)
    importlib.reload(client)
    proc.terminate()
    proc.wait(timeout=10)


def test_decouverte_des_outils(serveur):
    client, _ = serveur
    noms = {o.name for o in client.charger_outils_mcp()}
    assert noms == {"get_equipment_history", "get_open_tickets", "prepare_ticket"}  # create_ticket caché au LLM
    assert "create_ticket" in {o.name for o in client.charger_outils_mcp(tous=True)}


def test_historique(serveur):
    client, _ = serveur
    outil = {o.name: o for o in client.charger_outils_mcp()}["get_equipment_history"]
    res = client._decoder(outil.invoke({"equipement": "panneau de commande", "limite": 2}))
    ids = [i["id"] for i in res["interventions"]]
    assert ids == ["INT-0122", "INT-0117"]  # les plus récentes d'abord
    assert res["nombre_total"] == 3


def test_equipement_inconnu_renvoye_au_llm(serveur):
    client, _ = serveur
    outil = {o.name: o for o in client.charger_outils_mcp()}["get_equipment_history"]
    texte = str(outil.invoke({"equipement": "machine à café"}))
    assert "inconnu" in texte.lower()


def test_brouillon_puis_validation(serveur):
    client, donnees = serveur
    outils = {o.name: o for o in client.charger_outils_mcp()}
    brouillon = client._decoder(outils["prepare_ticket"].invoke({
        "equipement": "PANNEAU-CMD-03", "titre": "Voyant orange récurrent",
        "description": "Troisième occurrence en 2 mois.", "priorite": "haute",
        "sources": ["INT-0101", "INT-0117"]}))
    assert brouillon["statut"] == "brouillon" and brouillon["id"].startswith("BRO-")
    # rien n'est créé tant qu'un humain n'a pas validé
    stock = json.loads((donnees / "tickets.json").read_text(encoding="utf-8"))
    assert stock[brouillon["id"]]["statut"] == "brouillon"

    from maintidoc import access
    token = access.issue("approve", access.digest(client.lire_ticket(brouillon["id"])))
    with pytest.raises(Exception):
        client.valider_brouillon(brouillon["id"], "Aicha")
    ticket = client.valider_brouillon(brouillon["id"], token)
    assert client.valider_brouillon(brouillon["id"], token)["numero"] == ticket["numero"]
    assert client.call("get_open_tickets", equipment_id="PANNEAU-CMD-03")["tickets"]
    assert ticket["statut"] == "créé" and ticket["numero"] == "TCK-0001" and ticket["valide_par"] == "local"

    with pytest.raises(Exception, match="déjà"):  # pas de double création
        client.valider_brouillon(brouillon["id"], "Aicha")


def test_validation_sans_nom_refusee(serveur):
    client, _ = serveur
    with pytest.raises(Exception, match="validation humaine"):
        client.valider_brouillon("BRO-INCONNU", "  ")


def test_serveur_arrete(monkeypatch):
    import maintidoc.mcp_client as client
    monkeypatch.setattr(client, "MCP_URL", "http://127.0.0.1:1/mcp")
    with pytest.raises(RuntimeError, match="mcp_server"):
        client.charger_outils_mcp()


class LLMScripte(GenericFakeChatModel):
    def __init__(self, messages):
        super().__init__(messages=iter(messages))

    def bind_tools(self, tools, **kwargs):
        return self


def _appel(nom, **args):
    return AIMessage(content="", tool_calls=[{"name": nom, "args": args, "id": f"id-{nom}"}])


def test_agent_historique_puis_brouillon(serveur):
    client, _ = serveur
    llm = LLMScripte([
        _appel("get_equipment_history", equipement="PANNEAU-CMD-03"),
        _appel("prepare_ticket", equipement="PANNEAU-CMD-03", titre="Voyant orange récurrent",
               description="Déjà vu le 14/09 et le 20/10.", priorite="haute", sources=["INT-0101", "INT-0117"]),
        AIMessage(content="Brouillon créé, en attente de validation."),
    ])
    agent = create_agent(model=llm, tools=client.charger_outils_mcp())
    res = agent.invoke({"messages": [HumanMessage("Voyant orange sur le panneau, prépare un ticket")]})

    observations = [m for m in res["messages"] if isinstance(m, ToolMessage)]
    assert len(observations) == 2 and all(m.status != "error" for m in observations)
    assert "INT-0117" in observations[0].content
    assert "BRO-" in observations[1].content
    assert "validation" in res["messages"][-1].content


def test_erreur_outil_recuperable_par_l_agent(serveur):
    client, _ = serveur
    llm = LLMScripte([_appel("get_equipment_history", equipement="inconnu"), AIMessage(content="Équipement inconnu.")])
    agent = create_agent(model=llm, tools=client.charger_outils_mcp())
    res = agent.invoke({"messages": [HumanMessage("historique ?")]})
    obs = [m for m in res["messages"] if isinstance(m, ToolMessage)][0]
    assert "inconnu" in obs.content.lower()
    assert res["messages"][-1].content == "Équipement inconnu."


def test_fonctionne_dans_une_boucle_asyncio(serveur):
    """Cas d'un notebook Jupyter : une boucle tourne déjà."""
    client, _ = serveur

    async def dans_une_boucle():
        outils = client.charger_outils_mcp()
        return {o.name: o for o in outils}["get_equipment_history"].invoke({"equipement": "POMPE-01"})

    texte = asyncio.run(dans_une_boucle())
    assert "INT-0098" in str(texte)

def test_lire_brouillon(serveur):
    client, _ = serveur
    outils = {o.name: o for o in client.charger_outils_mcp()}
    b = client._decoder(outils["prepare_ticket"].invoke({
        "equipement": "POMPE-01", "titre": "Fuite", "description": "Fuite d'huile au joint."}))
    lu = client.lire_ticket(b["id"])
    assert lu["titre"] == "Fuite" and lu["statut"] == "brouillon"


def test_chargement_tolerant_sans_serveur(monkeypatch):
    import maintidoc.mcp_client as client
    monkeypatch.setattr(client, "MCP_URL", "http://127.0.0.1:1/mcp")
    assert client.charger_outils_mcp_si_disponible() == []


def test_decisions_et_identites(serveur):
    from maintidoc import access
    from maintidoc.api import app, limits
    from fastapi.testclient import TestClient
    import httpx
    client, _ = serveur
    assert httpx.get(client.MCP_URL,trust_env=False).status_code==403
    limits.clear()
    api=TestClient(app)
    def auth(user):
        return {"Authorization":"Bearer "+access.config()["accounts"][user]["token"]}
    tech=auth("technicien")
    draft=api.post("/drafts",headers=tech,json=dict(equipement="POMPE-01",titre="Fuite",description="Exemple"))
    assert draft.status_code==200
    identifier=draft.json()["id"]
    assert draft.json()["owner"]=="technicien"
    path="/drafts/"+identifier
    view=api.get(path,headers=tech).json()
    assert api.get(path,headers=auth("lecteur")).status_code==403
    body=dict(confirmed=True,approval_token=view["cancel"])
    assert api.post(path+"/approve",headers=tech,json=body).status_code==409
    assert api.post(path+"/cancel",headers=auth("local"),json=body).status_code==409
    assert api.post(path+"/cancel",headers=tech,json=body).json()["statut"]=="annulé"
    body["approval_token"]=view["approve"]
    assert api.post(path+"/approve",headers=tech,json=body).status_code==409


def test_demande_explicite_convoyeur(serveur):
    from maintidoc import workflow
    client, _ = serveur
    q = ("La courroie du CONVOYEUR-02 est cassée et toute la ligne de production est arrêtée. "
         "Consulte les dernières interventions et prépare un ticket de maintenance.")
    answer = workflow.run(q)["answer"]
    assert len(answer.brouillons)==1 and "INT-0131" in answer.text
    draft=client.call("get_ticket", ticket_id=answer.brouillons[0])
    assert draft["statut"]=="brouillon" and draft["sources"]==["INT-0131"]
    assert "sous tension" not in answer.text+draft["description"]
    assert not workflow.run("Ne prépare pas de ticket. Prépare un ticket pour CONVOYEUR-02 si nécessaire.")["answer"].brouillons
