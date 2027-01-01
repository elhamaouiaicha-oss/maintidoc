"""Passerelle Telegram privée. Les clés utilisateur ne transitent pas dans le chat."""
import json
import logging
import os
import httpx
from telegram.ext import Application, CommandHandler, MessageHandler, filters
from .access import STORE, config

API = os.getenv("MAINTIDOC_API","http://127.0.0.1:8011").rstrip("/")
BOT_FILE = STORE.parent / "telegram.json"


def account_for(uid, kind):
    if kind != "private":
        raise PermissionError
    mapping = json.loads(BOT_FILE.read_text(encoding="utf8"))["users"]
    name = mapping.get(str(uid))
    if not name or name == "local":
        raise PermissionError
    return config()["accounts"][name]["token"]


def format_answer(data):
    if data.get("statut") == "brouillon":
        return (f"Brouillon {data['id']} · {data['equipement']}\n"
                f"{data['titre']}\n{data['description']}\n\n"
                f"Priorité actuelle · {data['priorite']}\n"
                f"Sources · {', '.join(data.get('sources') or []) or 'aucune'}\n"
                "En attente de validation humaine.")
    if "interventions" in data:
        rows = [f"[{r['id']}] {r['date']} · {r['type']}\n{r['resume']}" for r in data["interventions"]]
        return f"{data['equipement']} · Historique de démonstration\n\n" + (
            "\n\n".join(rows) or "Aucune intervention.")
    if "text" in data:
        lines = [data["text"]]
        for item in data.get("citations", []):
            lines.append(f"[{item['reference']}] {item['document']} · p. {item['page']}")
        lines.extend(data.get("incertitudes", []))
        return "\n".join(lines)
    return json.dumps(data, ensure_ascii=False, indent=2)


async def handle(update, context):
    msg = update.effective_message
    if not msg or not update.effective_user:
        return
    try:
        secret = account_for(update.effective_user.id, update.effective_chat.type)
    except (PermissionError, KeyError, OSError):
        if update.effective_chat.type == "private":
            await msg.reply_text(f"Accès à configurer par l’administrateur. ID : {update.effective_user.id}")
        return
    command, _, arg = (msg.text or msg.caption or "").strip().partition(" ")
    command = command.split("@")[0].lower()
    try:
        async with httpx.AsyncClient(base_url=API, timeout=600, trust_env=False,
                  headers={"Authorization":f"Bearer {secret}"}) as api:
            async def request(method, path, **kw):
                result = await api.request(method,path,**kw)
                result.raise_for_status()
                return result.json()

            async def review(identifier):
                record = await request("GET","/drafts/"+identifier)
                preview = format_answer(record["draft"])
                if len(preview)>3700 or "approve" not in record:
                    await msg.reply_text("Consultez ce ticket depuis le client web.")
                    return
                context.user_data[identifier] = record
                await msg.reply_text(preview + f"\n\nAvis facultatif · /lora {identifier}\n/approve {identifier}\n/cancel {identifier}")

            if msg.photo:
                if (msg.photo[-1].file_size or 0)>6_000_000:
                    await msg.reply_text("Photo trop grande.")
                    return
                await msg.reply_text("Analyse de la photo en cours. Cela peut prendre plusieurs minutes.")
                photo = await msg.photo[-1].get_file()
                raw = bytes(await photo.download_as_bytearray())
                question = arg if command == "/analyze" else msg.caption
                data = await request("POST","/analyze",files={"photo":("image.jpg",raw,"image/jpeg")},
                                     data={"question":question or "Que montre cette photographie ?"})
            elif command == "/ask" and arg:
                data = await request("POST","/ask",json={"question":arg})
            elif command in ("/tickets","/history") and arg:
                import re
                if not re.fullmatch(r"[\w-]{1,80}", arg):
                    await msg.reply_text("Indiquez un identifiant, par exemple CONVOYEUR-02.")
                    return
                data = await request("GET",command+"/"+arg)
            elif command == "/create_ticket" and arg.count("|")==2:
                eq,title,body = [s.strip() for s in arg.split("|")]
                data = await request("POST","/drafts",json=dict(equipement=eq,titre=title,description=body))
                await review(data["id"])
                return
            elif command in ("/approve","/cancel") and arg in context.user_data:
                record = context.user_data[arg]
                result = await request("POST",f"/drafts/{arg}{command}",
                          json={"confirmed":True,"approval_token":record[command[1:]]})
                context.user_data.pop(arg,None)
                await msg.reply_text(f"{arg} · {result['statut']} {result.get('numero','')}")
                return
            elif command == "/lora" and arg.startswith("BRO-") and arg[4:].isalnum():
                try:
                    result = await request("POST", f"/drafts/{arg}/classification")
                except httpx.HTTPError:
                    await msg.reply_text("Avis indisponible. Vérifiez le brouillon avec /review.")
                    return
                await msg.reply_text(
                    f"Avis LoRA · {arg}\nCatégorie · {result['category']}\n"
                    f"Priorité suggérée · {result['priorite']}\n"
                    f"Bloquant · {'oui' if result['bloquant'] else 'non'}\n"
                    f"Aucune modification. Relire avec /review {arg}")
                return
            elif command == "/review" and arg.startswith("BRO-") and arg[4:].isalnum():
                await review(arg)
                return
            else:
                await msg.reply_text("/ask question\n/analyze en légende de la photo\n/history équipement\n"
                    "/tickets équipement\n/create_ticket équipement | titre | description\n"
                    "/lora BRO-… pour un avis facultatif\n/review BRO-…\n/approve BRO-… ou /cancel BRO-… après relecture")
                return
            text = format_answer(data)
            await msg.reply_text(text[:3900])
            for draft in data.get("brouillons", []):
                await review(draft)
    except (httpx.HTTPError, ValueError, KeyError):
        if msg.photo:
            await msg.reply_text("Analyse photo indisponible. Vérifiez la connexion et envoyez une vue nette de moins de 6 Mo.")
            return
        await msg.reply_text("Action refusée, expirée ou service indisponible. Relisez le brouillon avec /review.")


def main():
    logging.getLogger("httpx").setLevel(logging.WARNING)
    data = json.loads(BOT_FILE.read_text(encoding="utf8"))
    app = Application.builder().token(data["token"]).build()
    for name in ("start","ask","analyze","history","tickets","create_ticket","lora","review","approve","cancel"):
        app.add_handler(CommandHandler(name,handle))
    app.add_handler(MessageHandler(filters.PHOTO,handle))
    app.run_polling(drop_pending_updates=False)


if __name__ == "__main__":
    main()
