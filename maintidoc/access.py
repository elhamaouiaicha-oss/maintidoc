"""Comptes locaux révocables, périmètre documentaire et approbations signées."""
import hashlib
import hmac
import json
import os
import secrets
import time
from contextvars import ContextVar
from pathlib import Path

from .config import ROOT

STORE = Path(os.getenv("MAINTIDOC_KEYS", ROOT / ".local" / "accounts.json"))
actor = ContextVar("actor", default="local")


def config():
    if not STORE.is_file():
        raise PermissionError("Initialisez les comptes avec python -m maintidoc.access")
    return json.loads(STORE.read_text(encoding="utf8"))


def authenticate(token):
    if not token or not token.isascii():
        raise PermissionError("Authentification requise")
    for name, entry in config()["accounts"].items():
        if secrets.compare_digest(entry["token"], token):
            return name
    raise PermissionError("Compte inconnu")


def account():
    return config()["accounts"][actor.get()]


def roles():
    return account()["groups"]


def digest(ticket):
    raw = json.dumps(ticket, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def signature(action, name, data, deadline):
    payload = json.dumps([action, name, data, deadline], separators=(",", ":")).encode()
    return hmac.digest(config()["secret"].encode(), payload, "sha256").hex()


def issue(action, data, ttl=300):
    deadline = int(time.time()) + ttl
    name = actor.get()
    return f"{name}.{deadline}.{signature(action, name, data, deadline)}"


def check(token, action, data):
    try:
        name, end, sig = token.split(".")
        end = int(end)
        if (end >= time.time() and name in config()["accounts"]
                and hmac.compare_digest(signature(action, name, data, end), sig)):
            return name
    except (ValueError, TypeError, AttributeError):
        pass
    raise PermissionError("Autorisation absente, expirée ou non conforme")


def initialize():
    STORE.parent.mkdir(parents=True, exist_ok=True)
    if STORE.exists():
        return
    accounts = {name: {"groups": groups, "token": secrets.token_urlsafe(32)}
                for name, groups in [("local", ["public", "atelier", "admin"]),
                                     ("technicien", ["public", "atelier"]),
                                     ("lecteur", ["public"])]}
    with STORE.open("x", encoding="utf8") as out:
        json.dump({"secret": secrets.token_hex(32), "accounts": accounts}, out, indent=2)
    STORE.chmod(0o600)


if __name__ == "__main__":
    initialize()
    print("Comptes locaux disponibles dans", STORE)
