"""Client MCP de MaintiDoc : branche les outils du serveur MCP sur l'agent LangChain.

Les outils sont *découverts* auprès du serveur (MultiServerMCPClient.get_tools),
puis enveloppés pour fonctionner aussi avec un agent synchrone (Streamlit, CLI).

Séparation des pouvoirs : l'agent (LLM) ne reçoit que les outils de OUTILS_AGENT.
`create_ticket` n'est appelé que par `valider_brouillon`, depuis l'interface,
après clic d'un humain.
"""

from __future__ import annotations

import asyncio
import contextvars
from . import access
import json
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from langchain_mcp_adapters.client import MultiServerMCPClient

MCP_URL = os.getenv("MCP_URL", "http://localhost:23000/mcp")

# Outils visibles par le LLM. create_ticket en est exclu volontairement.
OUTILS_AGENT = {"get_equipment_history", "get_open_tickets", "prepare_ticket"}


def _client() -> MultiServerMCPClient:
    return MultiServerMCPClient(
        {"maintidoc": {"transport": "streamable_http", "url": MCP_URL, "headers": {"x-maintidoc": access.issue("mcp", "service")}}}
    )


def _executer(coroutine) -> Any:
    """Exécute une coroutine depuis du code synchrone (même dans un notebook)."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    with ThreadPoolExecutor(max_workers=1) as pool:  # une boucle tourne déjà
        return pool.submit(contextvars.copy_context().run, asyncio.run, coroutine).result()


def _explication_connexion(erreur: BaseException) -> RuntimeError:
    return RuntimeError(
        f"Serveur MCP injoignable ({MCP_URL}). Lancez-le dans un autre terminal : "
        f"`uv run python -m maintidoc.mcp_server`.\nDétail : {erreur}"
    )


async def _outils_async() -> list[BaseTool]:
    try:
        return await _client().get_tools()
    except Exception as erreur:
        raise _explication_connexion(erreur) from erreur


def _en_synchrone(outil: BaseTool) -> StructuredTool:
    """Ajoute un mode synchrone à un outil MCP (asynchrone par construction)."""

    def appeler(**arguments):
        # outil.coroutine renvoie (contenu, artefact) et lève ToolException si le serveur signale une erreur
        contenu, artefact = _executer(outil.coroutine(**arguments))
        return _en_texte(contenu), artefact  # texte simple : lisible par tous les LLM

    return StructuredTool(
        name=outil.name,
        description=outil.description,
        args_schema=outil.args_schema,
        func=appeler,
        coroutine=outil.coroutine,
        response_format=outil.response_format,
        handle_tool_error=True,  # une erreur du serveur devient une observation pour le LLM
    )


def charger_outils_mcp(tous: bool = False) -> list[StructuredTool]:
    """Outils MCP pour l'agent (get_equipment_history, prepare_ticket).

    `tous=True` renvoie aussi create_ticket : à ne jamais donner au LLM.
    """
    outils = _executer(_outils_async())
    if not tous:
        outils = [o for o in outils if o.name in OUTILS_AGENT]
    return [_en_synchrone(o) for o in outils]


def charger_outils_mcp_si_disponible() -> list[StructuredTool]:
    """Comme charger_outils_mcp, mais renvoie [] (avec un avertissement) si le serveur est éteint :
    le RAG continue de fonctionner sans les outils de maintenance."""
    try:
        return charger_outils_mcp()
    except RuntimeError as erreur:
        print(f"[MCP] indisponible, agent lancé sans outils de maintenance. {erreur}")
        return []


def lire_ticket(ticket_id: str) -> dict:
    """Relit un brouillon ou un ticket (écran de validation)."""
    outils = {o.name: o for o in _executer(_outils_async())}
    contenu, _ = _executer(outils["get_ticket"].coroutine(ticket_id=ticket_id))
    return _decoder(contenu)


def call(name, **kwargs):
    tools = {o.name: o for o in _executer(_outils_async())}
    content, _ = _executer(tools[name].coroutine(**kwargs))
    return _decoder(content)


def valider_brouillon(draft_id: str, approval_token: str, cancel=False) -> dict:
    if not approval_token.strip():
        raise ValueError("Une validation humaine est obligatoire")
    return call("cancel_ticket" if cancel else "create_ticket",
                draft_id=draft_id, approval_token=approval_token)


def _en_texte(contenu: Any) -> str:
    """Un résultat MCP est une chaîne ou une liste de blocs {"type": "text", "text": ...}."""
    if isinstance(contenu, list):
        return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in contenu)
    return contenu if isinstance(contenu, str) else json.dumps(contenu, ensure_ascii=False)


def _decoder(resultat: Any) -> dict:
    """Décode le JSON renvoyé par un outil MCP."""
    resultat = _en_texte(resultat) if isinstance(resultat, list) else resultat
    if isinstance(resultat, str):
        try:
            return json.loads(resultat)
        except ValueError:
            return {"texte": resultat}
    return resultat


INSTRUCTIONS_MCP = """\
Outils de maintenance (serveur MCP) :
- get_equipment_history : consulte l'historique des interventions d'un équipement. \
Appelle-le quand la demande concerne une panne, un voyant ou une anomalie sur un \
équipement identifié, pour vérifier si le problème est récurrent.
- get_open_tickets : liste les tickets ouverts pour un équipement.
- prepare_ticket : prépare un ticket en BROUILLON. Appelle-le seulement si la situation \
le justifie (panne avérée ou récurrente) ou si l'utilisateur le demande. Le ticket n'est \
JAMAIS créé par toi : dis qu'il est « en attente de validation » par un technicien, \
et indique l'identifiant du brouillon.
- Cite les interventions utilisées avec leur identifiant (ex. [INT-0117]). N'invente \
aucune intervention : si l'historique est vide ou l'équipement inconnu, dis-le.
"""
