"""Interface Streamlit de MaintiDoc : chargement du PDF, questions, réponses sourcées.

Lancer :  streamlit run app.py
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from maintidoc import db, tri, access
from maintidoc.config import settings
from maintidoc.mcp_client import lire_ticket, valider_brouillon

st.set_page_config(page_title="MaintiDoc", page_icon="🛠️", layout="wide")


@st.cache_resource
def _init() -> bool:
    db.init_db()
    return True


def _documents() -> list[dict]:
    with db.connect() as conn:
        return db.list_documents(conn)


def render_sources(hits: list[dict]) -> None:
    """Affiche les sources citées : texte, tableaux et images avec leur page."""
    if not hits:
        return
    with st.expander(f"Sources ({len(hits)})", expanded=False):
        for i, h in enumerate(hits, start=1):
            label = {"text": "Texte", "table": "Tableau", "image": "Image"}[h["kind"]]
            st.markdown(f"**[S{i}]** {h['filename']} — page {h['page']} — {label}")
            if h["kind"] == "image" and h.get("image_path") and Path(h["image_path"]).exists():
                st.image(h["image_path"], width=420)
            if h["kind"] == "table":
                st.code(h["content"], language=None)
            else:
                st.caption(h["content"][:700])


def render_brouillons(ids: list[str]) -> None:
    """Validation humaine : l'agent prépare un brouillon, le technicien décide de le créer."""
    for draft_id in dict.fromkeys(ids):
        try:
            b = lire_ticket(draft_id)
        except Exception as exc:
            st.warning(f"Brouillon {draft_id} illisible (serveur MCP arrêté ?) : {exc}")
            continue
        with st.container(border=True):
            st.markdown(f"**Ticket {draft_id}** — {b['equipement']} · priorité **{b['priorite']}**")
            st.write(b["titre"])
            st.caption(b["description"])
            if b.get("sources"):
                st.caption("Sources : " + ", ".join(b["sources"]))
            if b.get("sources_invalides"):
                st.warning("Références historiques non vérifiées pour cet équipement · "
                           + ", ".join(b["sources_invalides"]))
            if b["statut"] == "annulé":
                st.warning("Brouillon annulé.")
                continue
            if b["statut"] != "brouillon":
                st.success(f"Ticket {b['numero']} créé, validé par {b['valide_par']}.")
                continue
            st.info("Brouillon en attente de validation : aucun ticket n'est créé tant qu'un technicien n'a pas validé.")
            if tri.disponible():
                cle = f"avis_{draft_id}"
                if st.button("Proposer un classement LoRA", key=f"tri_{draft_id}"):
                    st.session_state.pop(cle, None)
                    try:
                        with st.spinner("Analyse du brouillon…"):
                            avis = tri.suggerer(b)
                        if avis:
                            st.session_state[cle] = (b["titre"], b["description"], avis)
                        else:
                            st.warning("Classement non conforme. Vérifiez le brouillon manuellement.")
                    except tri.EspaceInsuffisant as exc:
                        st.warning(str(exc))
                    except ImportError:
                        st.warning("Dépendances LoRA indisponibles. Vérifiez PEFT, Accelerate et Transformers.")
                    except Exception as exc:
                        import logging
                        logging.getLogger(__name__).exception("Échec du classement LoRA")
                        st.warning(f"Classement indisponible ({type(exc).__name__}). "
                                   "Consultez le journal Streamlit. Le brouillon reste accessible.")
                memo = st.session_state.get(cle)
                if memo and memo[:2] == (b["titre"], b["description"]):
                    st.caption("Avis expérimental. La priorité du ticket reste inchangée.")
                    st.json(memo[2])
            fingerprint = access.digest(b)
            st.caption(f"Compte connecté · {access.actor.get()}")
            confirm = st.checkbox("Je confirme ce contenu exact", key=f"confirm_{fingerprint}")
            ok = st.button("Valider et créer le ticket", key=f"ok_{fingerprint}", disabled=not confirm)
            cancel = st.button("Annuler le brouillon", key=f"cancel_{fingerprint}")
            if (ok and confirm) or cancel:
                try:
                    signed = access.issue("cancel" if cancel else "approve", fingerprint)
                    valider_brouillon(draft_id, signed, cancel)
                    st.rerun()
                except Exception:
                    st.error("Décision refusée. Rechargez et vérifiez le contenu du brouillon.")


def main() -> None:
    with st.sidebar:
        st.header("Accès MaintiDoc")
        key = st.text_input("Clé personnelle", type="password", key="credential")
        if not key:
            st.info("Utilisez votre clé locale attribuée par l’administrateur.")
            st.stop()
        try:
            user = access.authenticate(key)
        except PermissionError:
            st.error("Clé invalide.")
            st.stop()
        access.actor.set(user)
        if st.session_state.get("account") != user:
            for field in list(st.session_state):
                if field != "credential":
                    del st.session_state[field]
            st.session_state.account = user
        st.caption(f"Connecté · {user}")
        st.warning("Démonstration · Fiches pédagogiques et historique fictifs. Aucune intervention réelle.")
        if st.button("Déconnexion", on_click=st.session_state.clear):
            st.stop()

    try:
        _init()
    except Exception as exc:
        st.error(
            "Base PostgreSQL inaccessible. Lance `docker compose up -d` puis "
            f"recharge la page.\n\nDétail : {exc}"
        )
        st.stop()

    st.title("MaintiDoc — RAG multimodal agentique")
    st.caption("Texte, tableaux et figures de vos PDF — LLM local (Ollama), index PGVector.")

    review_area = st.container()
    # ---------------------------------------------------------------- barre latérale
    with st.sidebar:
        if "atelier" in access.roles() and st.toggle("Relire les exemples de recherche"):
            from maintidoc.review import render
            with review_area:
                render(st)
            return
        st.header("1. Document")
        admin = "admin" in access.roles()
        if admin and st.toggle("Inventaire des manuels métier"):
            from maintidoc.register import render
            with review_area:
                render(st,_documents())
            return
        manual_source,confirmed = None,False
        uploaded = st.file_uploader("Charger un PDF", type=["pdf"]) if admin else None
        if uploaded:
            group = st.selectbox("Accès au PDF", ["atelier","admin","public"])
            version = st.text_input("Version du document", "1", max_chars=30)
            family = st.text_input("Famille", "autre", max_chars=60)
            if st.checkbox("Manuel métier",key="manual-"+uploaded.file_id):
                manual_source = st.text_input("Provenance (éditeur, référence)",max_chars=160,key="src-"+uploaded.file_id)
                confirmed = st.checkbox("Je confirme les droits pour le groupe sélectionné",
                                        key="rights-"+uploaded.file_id+group)
        if uploaded is not None and st.button("Indexer ce PDF", type="primary"):
            from maintidoc.ingestion import ingest_pdf

            if manual_source is not None:
                from maintidoc.register import manual_record
                try:
                    manual_record(manual_source,family,version,confirmed)
                except ValueError as exc:
                    st.warning(str(exc))
                    st.stop()
            settings.uploads_dir.mkdir(parents=True, exist_ok=True)
            import hashlib
            import re
            if uploaded.size > 25_000_000 or not uploaded.getvalue().startswith(b"%PDF"):
                st.error("PDF attendu, 25 Mo maximum.")
                st.stop()
            folder = settings.uploads_dir / hashlib.sha256(uploaded.getbuffer()).hexdigest()
            folder.mkdir(exist_ok=True)
            target = folder / re.sub(r"[^\w .-]", "_", Path(uploaded.name).name)
            target.write_bytes(uploaded.getbuffer())
            bar = st.progress(0.0)
            status = st.empty()

            def progress(msg: str, frac: float) -> None:
                bar.progress(min(frac, 1.0))
                status.caption(msg)

            try:
                stats = ingest_pdf(target, progress, group=group, version=version, family=family,
                                   manual_source=manual_source, confirmed=confirmed)
                st.success(
                    f"{stats['text_chunks']} passages, {stats['tables']} tableaux, "
                    f"{stats['images']} images indexés."
                )
                st.session_state["doc_id"] = stats["doc_id"]
            except Exception as exc:
                st.error(f"Échec de l'indexation : {exc}")

        docs = _documents()
        options = {"Tous les documents": None}
        options.update(
            {f"{d['filename']} · v{d['metadata'].get('version','1')} · {d['doc_id'][:6]} ({d['n_pages']} p., {d['n_images']} img.)": d["doc_id"] for d in docs}
        )
        labels = list(options)
        default = 0
        if st.session_state.get("doc_id"):
            for i, lab in enumerate(labels):
                if options[lab] == st.session_state["doc_id"]:
                    default = i
        choice = st.selectbox("Document interrogé", labels, index=default)
        doc_id = options[choice]
        meta = next((d["metadata"] for d in docs if d["doc_id"]==doc_id),{})
        if meta.get("collection")=="FIST":
            st.caption(meta["edition"])
            st.warning("Document d’étude en anglais. Vérifiez la date et la procédure applicable à votre équipement.")
            if meta["url"].startswith("https://www.usbr.gov/power/data/fist/"):
                st.link_button("Consulter le PDF officiel",meta["url"])

        photo = st.file_uploader("Photographie à analyser", type=["jpg","jpeg","png","webp"])
        if photo:
            st.caption("La photo est analysée localement. Retirez-la pour revenir au mode agent.")
        st.header("2. Mode")
        mode = st.radio(
            "Pipeline",
            ["Agent LangChain", "RAG simple"],
            help="L'agent choisit ses outils de recherche et peut enchaîner plusieurs "
            "requêtes ; le RAG simple fait une seule récupération.",
        )
        st.caption(f"LLM : `{settings.llm_model}` · VLM : `{settings.vlm_model}`")
        if st.button("Effacer la conversation"):
            st.session_state["messages"] = []

    if meta.get("collection")=="FIST" and meta.get("url","").startswith("https://www.usbr.gov/power/data/fist/"):
        from maintidoc.manual_search import render
        render(st,doc_id,meta)
    if st.session_state.get("scope") != doc_id:
        st.session_state["messages"] = []
        st.session_state["scope"] = doc_id
    if "atelier" in access.roles():
        with st.expander("Historique et tickets ouverts"):
            from maintidoc.mcp_client import call
            equip = st.text_input("Identifiant de l’équipement", placeholder="CONVOYEUR-02")
            if st.button("Consulter", disabled=not equip.strip()):
                try:
                    st.json(call("get_equipment_history", equipement=equip))
                    st.json(call("get_open_tickets", equipment_id=equip))
                except Exception:
                    st.warning("Équipement inconnu ou serveur MCP inaccessible.")
    # ------------------------------------------------------------------ conversation
    st.session_state.setdefault("messages", [])
    for m in st.session_state["messages"]:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("steps"):
                st.caption("Outils appelés : " + " → ".join(m["steps"]))
            render_sources(m.get("sources", []))
            render_brouillons(m.get("brouillons", []))

    question = st.chat_input("Question sur un document, une photo ou une intervention…", max_chars=2000)
    if not question:
        return
    if not docs:
        st.warning("Indexez d'abord un PDF dans la barre latérale.")
        return

    history = [{"role": m["role"], "content": m["content"]} for m in st.session_state["messages"]]
    st.session_state["messages"].append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Recherche et génération en cours…"):
            brouillons: list[str] = []
            try:
                from maintidoc.workflow import run
                result = run(question, doc_id, photo.getvalue() if photo else None,
                             history, mode == "Agent LangChain")
                answer = result["answer"]
                text = answer.text
                if answer.incertitudes:
                    text += "\n\n" + " · ".join(answer.incertitudes)
                hits = [h.to_dict() for h in getattr(result.get("result"), "hits", [])]
                steps, brouillons = answer.etapes, answer.brouillons
            except ValueError:
                text = "Photo ou question invalide. Utilisez une image JPEG, PNG ou WebP de 6 Mo et 16 mégapixels maximum et une question de 2 000 caractères maximum."
                hits, steps, brouillons = [], [], []
            except Exception as exc:
                import logging
                logging.getLogger(__name__).error("Échec analyse (photo=%s) : %s", bool(photo), type(exc).__name__)
                brouillons = []
                text, hits, steps = "Analyse indisponible. Vérifiez la photo, Ollama et les services locaux.", [], []
        st.markdown(text)
        if steps:
            st.caption("Outils appelés : " + " → ".join(steps))
        render_sources(hits)
        render_brouillons(brouillons)

    st.session_state["messages"].append(
        {"role": "assistant", "content": text, "sources": hits, "steps": steps, "brouillons": brouillons}
    )


main()
