"""Relecture manuelle des groupes de candidats sans modifier le jeu de départ."""
from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3

from . import access
from .config import ROOT, settings

SOURCE = ROOT / "ranking" / "pairs.jsonl"


def require_role():
    if "atelier" not in access.roles():
        raise PermissionError("Accès atelier requis")


def connect():
    require_role()
    directory = settings.data_dir / "secure"
    directory.mkdir(exist_ok=True, parents=True)
    conn = sqlite3.connect(directory / "reviews.sqlite3", timeout=5)
    conn.execute("""CREATE TABLE IF NOT EXISTS decisions (
        revision INTEGER PRIMARY KEY, sample TEXT, reviewer TEXT, reviewed TEXT,
        selected TEXT, note TEXT)""")
    return conn


def decisions():
    with closing(connect()) as conn:
        return {key:dict(revision=rev, reviewer=user, reviewed=date,
                         selected=json.loads(selected), note=note)
                for rev,key,user,date,selected,note in conn.execute(
                    "SELECT * FROM decisions ORDER BY revision")}


def save(row, selected, note, revision):
    if not set(selected) <= {c["code"] for c in row["candidates"]}:
        raise ValueError("Passage inconnu")
    key = access.digest(row)
    with closing(connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        previous = conn.execute("SELECT max(revision) FROM decisions WHERE sample=?", (key,)).fetchone()[0]
        if previous != revision:
            raise ValueError("Une autre relecture a été enregistrée. Rechargez la page.")
        conn.execute("INSERT INTO decisions VALUES(NULL,?,?,?,?,?)", (
            key, access.actor.get(), datetime.now(timezone.utc).isoformat(),
            json.dumps(sorted(set(selected))), note[:500]))


def export(rows, records):
    require_role()
    for row in rows:
        review = records.get(access.digest(row))
        if review is None:
            continue
        labels = [{**c, "label":int(c["code"] in review["selected"])} for c in row["candidates"]]
        yield json.dumps({**row, "candidates":labels, "review":review}, ensure_ascii=False)+"\n"


def render(st):
    require_role()
    rows = [json.loads(line) for line in SOURCE.read_text(encoding="utf8").splitlines()]
    records = decisions()
    st.subheader("Relecture des passages")
    st.caption("Exemples fictifs. Évaluez la pertinence de chaque passage pour la question affichée.")
    split = st.radio("Jeu", ["train","val"], horizontal=True,
                     format_func=lambda v:"Entraînement" if v=="train" else "Validation")
    group = [r for r in rows if r["split"]==split]
    pending = [r for r in group if access.digest(r) not in records]
    n = sum(len(r["candidates"]) for r in group)
    count = n - sum(len(r["candidates"]) for r in pending)
    st.progress(count/n, text=f"{count} passages relus sur {n}")
    if records:
        st.download_button("Exporter les questions relues (les deux jeux)",
                           "".join(export(rows,records)), "relecture.jsonl", "application/x-ndjson")
    options = group if st.checkbox("Inclure les questions déjà relues") else pending
    if not options:
        st.success("Toutes les questions de ce jeu ont été relues.")
        return
    index = st.selectbox("Question", range(len(options)), format_func=lambda i:options[i]["query"])
    row = options[index]
    key = access.digest(row)
    record = records.get(key,{})
    version = key+str(record.get("revision"))
    st.write(row["query"])
    st.caption("Cochez tous les passages pertinents. Laissez tout décoché si aucun ne convient.")
    with st.form("review-"+version):
        selected = []
        for c in sorted(row["candidates"],key=lambda c:c["code"]):
            if st.checkbox(c["text"],value=c["code"] in record.get("selected",[]),
                           key=version+c["code"]):
                selected.append(c["code"])
        note = st.text_input("Commentaire facultatif", record.get("note",""), max_chars=500,key=version+"note")
        confirmed = st.checkbox("J’ai vérifié chaque passage pour cette question",key=version+"ok")
        if st.form_submit_button("Enregistrer la relecture"):
            if not confirmed:
                st.warning("Confirmez la vérification de tous les passages.")
            else:
                try:
                    save(row, selected, note, record.get("revision"))
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()
