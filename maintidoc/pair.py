"""Association locale unique d'un compte Telegram au rôle technicien."""
import getpass
import json
import secrets
import time

import httpx
from . import bot


def match(updates, challenge):
    for update in updates:
        msg = update.get("message", {})
        sender = msg.get("from", {})
        chat = msg.get("chat", {})
        if (chat.get("type") == "private" and sender.get("id")
                and sender["id"] == chat.get("id") and not sender.get("is_bot")
                and msg.get("text", "").strip() == challenge):
            return str(sender["id"])


def pair():
    if bot.BOT_FILE.exists():
        return True
    if not bot.config()["accounts"]["technicien"]["token"]:
        return False
    token = getpass.getpass("Colle le jeton BotFather (invisible), puis Entrée : ").strip()
    if not token or "/" in token:
        return False
    with httpx.Client(timeout=25, trust_env=False) as client:
        def call(method, **kwargs):
            response = client.post(f"https://api.telegram.org/bot{token}/{method}", json=kwargs)
            response.raise_for_status()
            return response.json()["result"]

        username = call("getMe")["username"]
        challenge = "/start " + secrets.token_hex(12)
        print(f"Ouvre https://t.me/{username} et envoie en privé dans les 3 minutes :")
        print(challenge)
        deadline = time.monotonic() + 180
        offset = 0
        while time.monotonic() < deadline:
            updates = call("getUpdates", offset=offset, timeout=12, allowed_updates=["message"])
            uid = match(updates, challenge)
            if uid:
                with bot.BOT_FILE.open("x", encoding="utf8") as f:
                    json.dump({"token":token,"users":{uid:"technicien"}}, f)
                print("Compte associé au rôle technicien.")
                return True
            if updates:
                offset = updates[-1]["update_id"] + 1
    print("Délai dépassé.")
    return False


if __name__ == "__main__":
    try:
        if pair():
            print("Démarrage du bot. Envoie /start dans Telegram. Ctrl+C pour arrêter.")
            bot.main()
    except KeyboardInterrupt:
        pass
    except Exception:
        print("Connexion impossible. Vérifie le jeton, Internet et les autres instances du bot.")
