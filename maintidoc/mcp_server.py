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
import re
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from mcp.server.fastmcp import FastMCP
from . import access
from starlette.responses import PlainTextResponse
import uvicorn

DATA_DIR = Path(os.getenv("MAINTIDOC_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
HOST = os.getenv("MCP_HOST", "127.0.0.1")  # local uniquement ; "0.0.0.0" expose le serveur au réseau
PORT = int(os.getenv("MCP_PORT", "23000"))

_verrou = threading.Lock()
mcp = FastMCP(name="maintidoc-mcp", host=HOST, port=PORT, stateless_http=True)


# ------------------------------------------------------------------ stockage
def _lire(nom: str, defaut):
    chemin = DATA_DIR / nom
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.is_file() else defaut


def _tickets() -> dict:
    return _lire("tickets.json", {})


def _ecrire_tickets(tickets: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temp = DATA_DIR / "tickets.tmp"
    temp.write_text(
        json.dumps(tickets, ensure_ascii=False, indent=2), encoding="utf-8"
    )


    temp.replace(DATA_DIR / "tickets.json")


def _can_read(ticket):
    return ticket.get("owner", "local") == access.actor.get() or "admin" in access.roles()


def _require_technician():
    if "atelier" not in access.roles():
        raise PermissionError("Habilitation atelier requise")


@mcp.tool()
def get_open_tickets(equipment_id: str) -> dict:
    """Liste les tickets déjà créés et encore ouverts pour cet équipement."""
    _require_technician()
    key = _resoudre_equipement(equipment_id)
    if not key:
        raise ValueError("Équipement inconnu")
    rows = [t for t in _tickets().values() if _can_read(t) and
            t["equipement"] == key and t["statut"] == "créé"]
    tickets = []
    lines = [f"{key} · {len(rows)} ticket(s) ouvert(s)"]
    for row in rows:
        item = {k: row[k] for k in ("numero", "titre", "priorite", "statut", "cree_le") if k in row}
        refs = row.get("sources") or []
        invalid = invalid_references(key, refs)
        item["sources"] = [ref for ref in refs if not any(i in ref.upper() for i in invalid)]
        lines.append(f"\n{item['numero']} · priorité {item['priorite']}\n{item['titre']}")
        if invalid:
            item["sources_invalides"] = invalid
            lines.append("⚠ Référence inconnue ou liée à un autre équipement : " + ", ".join(invalid))
        if item["sources"]:
            lines.append("Sources : " + ", ".join(item["sources"]))
        tickets.append(item)
    return {"equipement": key, "tickets": tickets, "text": "\n".join(lines)}


def _resoudre_equipement(texte: str) -> str | None:
    """Retrouve l'identifiant d'un équipement à partir de son id ou de son nom."""
    cle = texte.strip().lower()
    if not cle:
        return None
    for identifiant, nom in _lire("interventions.json", {}).get("equipements", {}).items():
        if cle == identifiant.lower() or cle in nom.lower():
            return identifiant
    return None


# --------------------------------------------------------------------- outils
@mcp.tool()
def get_equipment_history(equipement: str = "", limite: int = 5, equipment_id: str = "") -> dict:
    """Consulte l'historique des dernières interventions de maintenance d'un équipement.

    Lecture seule. `equipement` : identifiant (ex. "PANNEAU-CMD-03") ou nom
    (ex. "panneau de commande"). `limite` : nombre d'interventions (1 à 20,
    les plus récentes d'abord). Utile pour repérer une panne récurrente avant
    de préparer un ticket.
    """
    _require_technician()
    if equipment_id and equipement and equipment_id != equipement:
        raise ValueError("Identifiants contradictoires")
    equipement = equipment_id or equipement
    if not equipement.strip():
        raise ValueError("Identifiant obligatoire")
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


def invalid_references(equipment, sources):
    """Contrôle les identifiants d'intervention, y compris dans une citation composée."""
    known = {i["id"] for i in _lire("interventions.json", {}).get("interventions", [])
             if i["equipement"] == equipment}
    cited = {ref.upper() for source in sources
             for ref in re.findall(r"(?<!\w)INT-[\w-]+", source, re.I)}
    return sorted(cited - known)


def check_sources(equipment, sources):
    if invalid_references(equipment, sources):
        raise ValueError("Référence inconnue ou liée à un autre équipement. "
                         "Consultez get_equipment_history pour cet équipement.")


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
    _require_technician()
    identifiant = _resoudre_equipement(equipement)
    if identifiant is None:
        raise ValueError(f"Équipement inconnu : {equipement!r}")
    if not titre.strip() or not description.strip():
        raise ValueError("Le titre et la description sont obligatoires.")

    check_sources(identifiant, sources or [])
    brouillon = {
        "id": f"BRO-{uuid.uuid4().hex[:8].upper()}",
        "statut": "brouillon",
        "owner": access.actor.get(),
        "equipement": identifiant,
        "titre": titre.strip(),
        "description": description.strip(),
        "priorite": priorite,
        "sources": sources or [],
        "prepare_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    with _verrou:
        tickets = _tickets()
        from .approval import pending
        pending(brouillon["id"],access.digest(brouillon))
        tickets[brouillon["id"]] = brouillon
        _ecrire_tickets(tickets)
    return {**brouillon, "message": "Brouillon enregistré : en attente de validation humaine."}


@mcp.tool()
def get_ticket(ticket_id: str) -> dict:
    """Lit un brouillon ou un ticket (par son identifiant). Lecture seule.

    Sert à l'interface pour montrer au technicien ce qu'il s'apprête à valider.
    """
    _require_technician()
    ticket = _tickets().get(ticket_id)
    if ticket is None or not _can_read(ticket):
        raise ValueError(f"Ticket introuvable : {ticket_id}")
    if ticket["statut"] != "brouillon":
        invalid = invalid_references(ticket["equipement"], ticket.get("sources") or [])
        if invalid:
            return {**ticket, "sources_invalides": invalid}
    return ticket


@mcp.tool()
def create_ticket(draft_id: str = "", approval_token: str = "", equipment_id: str = "",
                  title: str = "", description: str = "") -> dict:
    """Applique uniquement une décision signée concernant ce brouillon précis."""
    fields = (equipment_id,title,description)
    return _decide(draft_id, approval_token, "approve", fields if any(fields) else None)


@mcp.tool()
def cancel_ticket(draft_id: str, approval_token: str) -> dict:
    """Annule un brouillon sur décision explicite."""
    return _decide(draft_id, approval_token, "cancel")


def _decide(draft_id, token, action, fields=None):
    _require_technician()
    with _verrou:
        tickets = _tickets()
        if fields:
            matches = [t for t in tickets.values() if _can_read(t)
                       and (not draft_id or t["id"] == draft_id)
                       and (t["equipement"],t["titre"],t["description"]) == fields]
            valid = []
            for item in matches:
                if item["statut"]=="brouillon":
                    try:
                        access.check(token,action,access.digest(item))
                    except PermissionError:
                        continue
                elif item.get("decision") != [action,access.actor.get(),access.digest(token)]:
                    continue
                valid.append(item["id"])
            if len(valid)!=1:
                raise PermissionError("Brouillon signé requis")
            draft_id = valid[0]
        ticket = tickets.get(draft_id)
        if not ticket or not _can_read(ticket):
            raise ValueError("Brouillon introuvable")
        fingerprint = access.digest(token)
        if ticket["statut"] != "brouillon":
            if ticket.get("decision") == [action, access.actor.get(), fingerprint]:
                return ticket
            raise ValueError("Brouillon déjà traité")
        user = access.check(token, action, access.digest(ticket))
        if user != access.actor.get():
            raise PermissionError("Identité différente")
        if action == "approve":
            check_sources(ticket["equipement"], ticket.get("sources") or [])
        from .approval import resume
        resume(ticket,action)
        ticket.update(decision=[action, user, fingerprint], valide_par=user,
                      statut="créé" if action == "approve" else "annulé",
                      decide_le=datetime.now(timezone.utc).isoformat())
        if action == "approve":
            number = max((int(t["numero"].split("-")[-1]) for t in tickets.values()
                          if t.get("numero")), default=0) + 1
            ticket.update(numero=f"TCK-{number:04d}", cree_le=ticket["decide_le"])
        _ecrire_tickets(tickets)
        return ticket


class Guard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        try:
            auth = dict(scope["headers"]).get(b"x-maintidoc", b"").decode("ascii")
            user = access.check(auth, "mcp", "service")
        except (PermissionError, UnicodeError):
            return await PlainTextResponse("Accès refusé", 403)(scope, receive, send)
        marker = access.actor.set(user)
        try:
            await self.app(scope, receive, send)
        finally:
            access.actor.reset(marker)


if __name__ == "__main__":
    access.config()
    uvicorn.run(Guard(mcp.streamable_http_app()), host=HOST, port=PORT, access_log=False)
