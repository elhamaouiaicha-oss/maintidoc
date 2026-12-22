"""Serveur MCP de MaintiDoc (Étape 3).

Il expose à l'agent les outils « métier » de la maintenance, séparés du RAG :

- get_equipment_history : consulte l'historique des interventions (lecture seule) ;
- prepare_ticket        : prépare un ticket en BROUILLON (rien n'est créé) ;
- get_ticket            : relit un brouillon (pour l'écran de validation) ;
- create_ticket         : transforme un brouillon en ticket, sur validation humaine.

`create_ticket` est volontairement absent de la liste d'outils donnée au LLM
(voir mcp_client.OUTILS_AGENT) : seule l'interface (bouton « Valider ») l'appelle.

Lancement :  uv run python -m maintidoc.mcp_server
Transport :  streamable-http, http://localhost:23000/mcp (comme dans le cours)
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from mcp.server.fastmcp import FastMCP

DATA_DIR = Path(os.getenv("MAINTIDOC_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
HOST = os.getenv("MCP_HOST", "127.0.0.1")  # local uniquement ; "0.0.0.0" expose le serveur au réseau
PORT = int(os.getenv("MCP_PORT", "23000"))

_verrou = threading.Lock()
mcp = FastMCP(name="maintidoc-mcp", host=HOST, port=PORT)


# ------------------------------------------------------------------ stockage
def _lire(nom: str, defaut):
    chemin = DATA_DIR / nom
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.is_file() else defaut


def _tickets() -> dict:
    return _lire("tickets.json", {})


def _ecrire_tickets(tickets: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "tickets.json").write_text(
        json.dumps(tickets, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _resoudre_equipement(texte: str) -> str | None:
    """Retrouve l'identifiant d'un équipement à partir de son id ou de son nom."""
    cle = texte.strip().lower()
    for identifiant, nom in _lire("interventions.json", {}).get("equipements", {}).items():
        if cle == identifiant.lower() or cle in nom.lower():
            return identifiant
    return None


# --------------------------------------------------------------------- outils
@mcp.tool()
def get_equipment_history(equipement: str, limite: int = 5) -> dict:
    """Consulte l'historique des dernières interventions de maintenance d'un équipement.

    Lecture seule. `equipement` : identifiant (ex. "PANNEAU-CMD-03") ou nom
    (ex. "panneau de commande"). `limite` : nombre d'interventions (1 à 20,
    les plus récentes d'abord). Utile pour repérer une panne récurrente avant
    de préparer un ticket.
    """
    identifiant = _resoudre_equipement(equipement)
    if identifiant is None:
        connus = list(_lire("interventions.json", {}).get("equipements", {}))
        raise ValueError(f"Équipement inconnu : {equipement!r}. Équipements connus : {connus}")

    limite = max(1, min(int(limite), 20))
    toutes = [
        i for i in _lire("interventions.json", {}).get("interventions", [])
        if i["equipement"] == identifiant
    ]
    toutes.sort(key=lambda i: i["date"], reverse=True)
    return {
        "equipement": identifiant,
        "nombre_total": len(toutes),
        "interventions": toutes[:limite],
    }


@mcp.tool()
def prepare_ticket(
    equipement: str,
    titre: str,
    description: str,
    priorite: Literal["basse", "normale", "haute", "critique"] = "normale",
    sources: list[str] | None = None,
) -> dict:
    """Prépare un ticket de maintenance en BROUILLON. Aucun ticket n'est créé.

    Le brouillon doit être validé par un technicien habilité avant création :
    ne dis jamais à l'utilisateur que le ticket est créé, dis qu'il est « en
    attente de validation ». `sources` : références utilisées (ex. "manuel.pdf,
    p. 12", "INT-0117").
    """
    identifiant = _resoudre_equipement(equipement)
    if identifiant is None:
        raise ValueError(f"Équipement inconnu : {equipement!r}")
    if not titre.strip() or not description.strip():
        raise ValueError("Le titre et la description sont obligatoires.")

    brouillon = {
        "id": f"BRO-{uuid.uuid4().hex[:8].upper()}",
        "statut": "brouillon",
        "equipement": identifiant,
        "titre": titre.strip(),
        "description": description.strip(),
        "priorite": priorite,
        "sources": sources or [],
        "prepare_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    with _verrou:
        tickets = _tickets()
        tickets[brouillon["id"]] = brouillon
        _ecrire_tickets(tickets)
    return {**brouillon, "message": "Brouillon enregistré : en attente de validation humaine."}


@mcp.tool()
def get_ticket(ticket_id: str) -> dict:
    """Lit un brouillon ou un ticket (par son identifiant). Lecture seule.

    Sert à l'interface pour montrer au technicien ce qu'il s'apprête à valider.
    """
    ticket = _tickets().get(ticket_id)
    if ticket is None:
        raise ValueError(f"Ticket introuvable : {ticket_id}")
    return ticket


@mcp.tool()
def create_ticket(draft_id: str, valide_par: str) -> dict:
    """Crée réellement le ticket à partir d'un brouillon, après validation humaine.

    RÉSERVÉ à l'interface de validation : ne pas exposer au LLM.
    `valide_par` : nom du technicien qui a relu et validé le brouillon.
    """
    if not valide_par.strip():
        raise ValueError("Une validation humaine (valide_par) est obligatoire.")
    with _verrou:
        tickets = _tickets()
        ticket = tickets.get(draft_id)
        if ticket is None:
            raise ValueError(f"Brouillon introuvable : {draft_id}")
        if ticket["statut"] != "brouillon":
            raise ValueError(f"{draft_id} est déjà au statut « {ticket['statut']} ».")
        ticket.update(
            statut="créé",
            numero=f"TCK-{len([t for t in tickets.values() if t['statut'] == 'créé']) + 1:04d}",
            valide_par=valide_par.strip(),
            cree_le=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        _ecrire_tickets(tickets)
    return ticket


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
